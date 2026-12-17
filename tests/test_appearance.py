"""Appearance captions see actual pixels without a target or a contact-action path."""
import io
import time
from types import SimpleNamespace
import httpx
import numpy as np
import pytest
from PIL import Image
from pyrualean.appearance import describe_sample


def fixture_robot(bad_mask=False):
    image=Image.fromarray(np.full((8,8,3),[120,70,20],np.uint8));png=io.BytesIO();image.save(png,format="PNG")
    mask=np.ones((3,3)if bad_mask else(8,8),bool);data=io.BytesIO();np.savez(data,array=mask)
    def artifact(name,step):return data.getvalue()if name=="mask.npz"else png.getvalue()
    robot=SimpleNamespace(artifact=artifact,_image_name=lambda c,r:"rgb.png",_subgoal="Secret expected Ketchup target")
    return robot,{"sample_id":"s1","step":2,"box":[0,0,8,8],"mask_artifact":"mask.npz"}


def test_blind_request_has_no_target_and_returns_only_bounded_evidence(tmp_path,monkeypatch):
    robot,frame=fixture_robot();seen=[]
    def post(client,url,*,json,timeout):
        seen.append(json)
        text=" ".join(x.get("text","")for x in json["messages"][0]["content"])
        assert "Ketchup" not in text and "Secret" not in text
        assert json["chat_template_kwargs"]=={"enable_thinking":False} and "tools"not in json
        assert len([x for x in json["messages"][0]["content"]if x["type"]=="image_url"])==2
        return httpx.Response(200,request=httpx.Request("POST",url),json={"choices":[{"message":{"content":'{"visible_content":"A BBQ bottle.","readable_text":["BBQ"],"uncertainty":""}'}}],"usage":{"total_tokens":100}})
    monkeypatch.setattr(httpx.Client,"post",post)
    result=describe_sample(robot,"agentview",frame,base_url="http://localhost:18829/v1",model="small",deadline=time.perf_counter()+20,out_dir=tmp_path)
    assert result["visible_content"]=="A BBQ bottle."and result["status"]=="described"
    assert "fallible"in result["meaning"]and"verified"not in result
    assert len(seen)==1 and(tmp_path/"s1.json").exists()


@pytest.mark.parametrize("failure",["timeout","malformed"])
def test_bad_caption_returns_unknown_once_without_retry_or_action(tmp_path,monkeypatch,failure):
    robot,frame=fixture_robot();seen=[]
    def post(client,url,*,json,timeout):
        seen.append(url)
        if failure=="timeout":raise httpx.ReadTimeout("slow")
        return httpx.Response(200,request=httpx.Request("POST",url),json={"choices":[{"message":{"content":"not JSON"}}]})
    monkeypatch.setattr(httpx.Client,"post",post)
    result=describe_sample(robot,"agentview",frame,base_url="http://localhost:18829/v1",model="small",deadline=time.perf_counter()+20,out_dir=tmp_path)
    assert result["status"]=="unknown"and len(seen)==1
    assert "visible_content"not in result


def test_misaligned_mask_is_unknown_before_any_model_request(tmp_path,monkeypatch):
    robot,frame=fixture_robot(True)
    monkeypatch.setattr(httpx.Client,"post",lambda *a,**kw:pytest.fail("No inference for misaligned masks"))
    result=describe_sample(robot,"wrist",frame,base_url="http://localhost:18829/v1",model="small",deadline=time.perf_counter()+20,out_dir=tmp_path)
    assert result["status"]=="unknown"and"align"in result["uncertainty"]
