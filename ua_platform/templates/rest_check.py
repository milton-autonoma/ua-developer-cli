import os, json, httpx
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from main import app

with TestClient(app) as client, patch.dict(os.environ, {"UA_REST_BASE_URL":"https://example.invalid"}), patch("httpx.get") as get:
    assert client.get("/health").status_code == 200
    for route in json.loads(Path("ua-service.yaml").read_text())["routes"]:
        url=route.format(student_id="demo-001")
        upstream="https://example.invalid"+url
        request=httpx.Request("GET",upstream)
        get.reset_mock()
        get.side_effect=None
        assert client.get(route.format(student_id="other")).status_code==404
        get.assert_not_called()
        for status,body,expected in [(200,dict(student_id="demo-001",synthetic=True,data=17),200),
                                     (200,{},502),(302,{},502),(500,{},502)]:
            get.return_value=httpx.Response(status,json=body,request=request)
            response=client.get(url)
            assert response.status_code==expected
            if expected==200:
                assert response.json()==body
                assert get.call_args.args[0]==upstream
        get.side_effect=httpx.ReadTimeout("timeout")
        assert client.get(url).status_code==504
        with patch.dict(os.environ,{"UA_REST_BASE_URL":""}):
            assert client.get(url).status_code==503
        print("PASS REST",route)
