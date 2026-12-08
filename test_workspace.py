"""Integration checks using real saved masks; never changes the user's runtime."""
import base64
import json
import tempfile
import threading
import sys
import os
import subprocess
from types import SimpleNamespace
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

import app
import workspace
import numpy as np


class WorkspaceIntegration(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.patches = [patch.object(workspace, 'ROOT', root),
                        patch.object(app, 'RUNTIME_ROOT', root),
                        patch.object(app, 'ARTIFACT_ROOT', root / 'artifacts'),
                        patch.object(app, 'HISTORY_PATH', root / 'history.json')]
        for item in self.patches:
            item.start()
        self.server = app.create_server('127.0.0.1', 0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    def request(self, path, body=None):
        request = urllib.request.Request(self.base + path,
                  data=None if body is None else json.dumps(body).encode(),
                  headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(request) as response:
            return json.load(response)

    def test_real_reading_calibration_and_history(self):
        sample = app.sample_records()[0]
        saved = self.request('/api/analyze', {'sample_id': sample['id']})['analysis']
        self.assertAlmostEqual(saved['result']['value'], sample['result']['value'], places=6)
        self.request('/api/workspace', {'calibration': {'max_value': 5, 'min_tick': .1}})
        image = app.DATA_ROOT / sample['filename']
        prediction = app.DATA_ROOT / 'predictions' / (sample['source_id'] + '.json')
        uploaded = self.request('/api/analyze', {
            'image_name': image.name, 'image_base64': base64.b64encode(image.read_bytes()).decode(),
            'prediction_text': prediction.read_text('utf-8'), 'use_active_calibration': True,
        })['analysis']
        self.assertAlmostEqual(uploaded['result']['value'], 2 * saved['result']['value'], places=6)
        self.assertEqual(uploaded['calibration_snapshot']['max_value'], 5)
        self.assertEqual(uploaded['inference_snapshot']['mode'], 'uploaded_prediction')
        again = self.request('/api/analyze', {'sample_id': sample['id']})['analysis']
        self.assertEqual(again['calibration_snapshot']['max_value'], 2.5)
        history = self.request('/api/history')['history']
        original = next(x for x in history if x['id'] == saved['id'])
        self.assertEqual(original['calibration_snapshot']['max_value'], 2.5)
        self.assertEqual(self.request('/api/workspace', {'calibration': {}})['active_calibration']['max_value'], 2.5)

    def test_invalid_calibration_and_inference_do_not_persist(self):
        original = self.request('/api/workspace')
        for body in ({'calibration': {'max_value': -1}},
                     {'calibration': {'min_tick': 0}},
                     {'calibration': {'start_angle_deg': float('nan')}},
                     {'calibration': {'normal_range': [0, 9]}},
                     {'calibration': {'normal_range': [0]}},
                     {'inference': {'confidence': 1.5}},
                     {'inference': {'image_size': 641}}):
            with self.subTest(body=body), self.assertRaises(urllib.error.HTTPError) as caught:
                self.request('/api/workspace', body)
            self.assertEqual(caught.exception.code, 400)
        self.assertEqual(self.request('/api/workspace'), original)

    def test_registry_requires_compatible_file_and_does_not_claim_validation(self):
        payload = {'filename': 'weights.exe', 'data': base64.b64encode(b'not real weights').decode(),
                   'classes': {'dial': 'gauge dial', 'needle': 'needle', 'ticks': 'ticks'}}
        with self.assertRaises(urllib.error.HTTPError):
            self.request('/api/models/import', payload)
        payload['filename'] = 'weights.pt'
        result = self.request('/api/models/import', payload)
        self.assertEqual(result['models'][0]['status'], 'imported_unverified')
        self.assertEqual(result['active_model'], result['models'][0]['id'])
        result = self.request('/api/workspace', {'inference': {'confidence': .4, 'iou': .6, 'image_size': 320}})
        self.assertEqual(result['inference']['confidence'], .4)
        with self.assertRaises(ValueError):
            workspace.predict(None, 'missing', {}, Path(self.temp.name) / 'unused.json')

    def test_adapter_translates_masks_and_rejects_multiple_dials(self):
        # Fake only the model boundary: decoding and geometry use the real engine.
        sample = app.sample_records()[0]
        prediction = app.DATA_ROOT / 'predictions' / (sample['source_id'] + '.json')
        masks = app.resolve_class_masks(app.decode_roboflow_masks(prediction),
                                      app.load_calibration(app.get_config_path()).class_aliases)
        class Tensor:
            def __init__(self, data): self.data = np.asarray(data)
            def cpu(self): return self
            def numpy(self): return self.data
        output = SimpleNamespace(names={0: 'face', 1: 'pointer', 2: 'marks'},
                   masks=SimpleNamespace(data=Tensor([masks[k] for k in ('dial', 'needle', 'ticks')])),
                   boxes=SimpleNamespace(cls=Tensor([0, 1, 2]), conf=Tensor([.9, .9, .9])))
        model = SimpleNamespace(predict=lambda **options: [output])
        entry = workspace.import_model({'filename': 'test.pt', 'data': 'eA==',
                 'classes': {'dial': 'face', 'needle': 'pointer', 'ticks': 'marks'}})['models'][0]
        path = Path(self.temp.name) / 'converted.json'
        with patch.dict(sys.modules, {'ultralytics': SimpleNamespace(YOLO=lambda *a, **k: model)}), \
             patch.object(workspace.importlib.util, 'find_spec', return_value=True):
            image = app.cv_read_image(app.DATA_ROOT / sample['filename'])
            provenance = workspace.predict(image, entry['id'], workspace.DEFAULT_INFERENCE, path)
            item = app.run_analysis(image=image, prediction_path=path,
                   config_id='pressure_gauge_0_2_5', source='upload', filename='adapter.jpg', provenance=provenance)
            self.assertAlmostEqual(item['result']['value'], sample['result']['value'], places=6)
            self.assertEqual(workspace.read_settings()['models'][0]['status'], 'inference_verified')
            output.boxes.cls = Tensor([0, 0, 2])
            with self.assertRaisesRegex(ValueError, '唯一表盘'):
                workspace.predict(image, entry['id'], workspace.DEFAULT_INFERENCE, path)

    def test_reading_workspace_review_and_csv_export(self):
        created = self.request('/api/reading-workspaces', {'name': 'A线压力表', 'description': '设备巡检'})
        workspace_id = created['active_reading_workspace']
        sample = app.sample_records()[0]
        item = self.request('/api/analyze', {'sample_id': sample['id'], 'workspace_id': workspace_id})['analysis']
        self.assertEqual(item['workspace_id'], workspace_id)
        self.request('/api/readings/update', {'id': item['id'], 'reviewed': True,
                     'asset_id': 'PT-101', 'note': '人工确认清晰'})
        saved = self.request('/api/history')['history'][0]
        self.assertEqual(saved['review'], {'reviewed': True, 'asset_id': 'PT-101', 'note': '人工确认清晰'})
        with urllib.request.urlopen(self.base + '/api/readings/export.csv?workspace=' + workspace_id) as response:
            csv_text = response.read().decode('utf-8-sig')
        rows = list(__import__('csv').DictReader(csv_text.splitlines()))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['asset_id'], 'PT-101')
        self.assertEqual(rows[0]['reviewed'], 'True')
        self.assertEqual(rows[0]['display_value'], str(item['result']['display_value']))

    def test_cloud_auth_covers_ui_api_and_files_but_allows_health(self):
        with patch.dict(os.environ, {'GAUGE_ACCESS_PASSWORD': 'test-password', 'GAUGE_ACCESS_USER': 'gauge'}):
            self.assertEqual(self.request('/api/health'), {'ok': True})
            for path in ('/', '/api/history', '/api/workspace', '/static/app.js',
                         '/api/readings/export.csv', '/media/runtime/not-found/input.png'):
                with self.subTest(path=path), self.assertRaises(urllib.error.HTTPError) as caught:
                    self.request(path)
                self.assertEqual(caught.exception.code, 401)
            for method, path in (('POST', '/api/reading-workspaces'), ('DELETE', '/api/history')):
                request = urllib.request.Request(self.base + path, data=b'{}', method=method)
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    urllib.request.urlopen(request)
                self.assertEqual(caught.exception.code, 401)
            token = base64.b64encode(b'gauge:test-password').decode()
            request = urllib.request.Request(self.base + '/api/workspace', headers={'Authorization': 'Basic ' + token})
            with urllib.request.urlopen(request) as response:
                self.assertEqual(response.status, 200)

    def test_cloud_refuses_startup_without_required_password(self):
        with patch.dict(os.environ, {'GAUGE_REQUIRE_AUTH': 'true', 'GAUGE_ACCESS_PASSWORD': ''}):
            with self.assertRaisesRegex(ValueError, 'GAUGE_ACCESS_PASSWORD'):
                app.create_server('127.0.0.1', 0)

    def test_external_data_directory_survives_new_process(self):
        data_dir = str(Path(self.temp.name) / 'persistent-data')
        env = {**os.environ, 'GAUGE_DATA_DIR': data_dir, 'GAUGE_REQUIRE_AUTH': 'false'}
        create = "import workspace; workspace.create_reading_workspace({'name':'persistent-check'})"
        verify = (
            "import app,workspace; "
            "assert app.RUNTIME_ROOT == workspace.ROOT; "
            "assert workspace.read_settings()['reading_workspaces'][-1]['name']=='persistent-check'"
        )
        for script in (create, verify):
            subprocess.run([sys.executable, '-c', script], cwd=app.APP_ROOT, env=env,
                           check=True, capture_output=True, timeout=30)


if __name__ == '__main__':
    unittest.main()
