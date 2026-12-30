from __future__ import annotations
from pathlib import Path
import yaml
ROOT = Path(__file__).resolve().parents[1]

def test_clamav_isolated_to_api_scanner_network_without_host_port():
    compose = yaml.safe_load((ROOT / 'compose.yaml').read_text(encoding='utf-8'))
    services = compose['services']
    api, clamav = services['holding-smart'], services['clamav']
    assert set(clamav.get('networks', [])) == {'malware_scan'}
    assert set(api.get('networks', [])) == {'default', 'malware_scan'}
    assert 'ports' not in clamav
    assert 'holding_smart_clamav' in compose['volumes']
    assert compose['networks']['malware_scan'].get('internal', False) is False
