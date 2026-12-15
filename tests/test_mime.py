import json
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from src.mime import run_slot, load_catalog
from src.threads_client import ThreadsClient

NOON = datetime(2026, 12, 14, 5, 15, tzinfo=timezone.utc)
EVENING = NOON + timedelta(hours=7)


@pytest.fixture
def setup(tmp_path):
    path = tmp_path / "posted.json"
    path.write_text('{"posted":[]}')
    threads, fb = Mock(), Mock()
    threads.publish_gallery.return_value = "tp"
    threads.publish_video.return_value = "tv"
    fb.publish_photo_post.return_value = "fp"
    fb.publish_reel.return_value = "fv"
    return path, threads, fb, Mock(return_value="caption"), Mock()


def test_daily_pair_and_repeated_triggers(setup):
    path, threads, fb, _, _ = setup
    for now in (NOON, NOON, EVENING, EVENING):
        run_slot(now, *setup)
    history = json.loads(path.read_text())["posted"]
    assert [e["kind"] for e in history] == ["photo", "reel"]
    assert len({e["item_id"] for e in history}) == 2
    assert fb.publish_photo_post.call_args == threads.publish_gallery.call_args
    assert fb.publish_reel.call_args == threads.publish_video.call_args
    assert len(fb.publish_photo_post.call_args.args[1]) in (3, 4)
    assert fb.publish_reel.call_args.args[1].endswith(".mp4")
    assert len(fb.mock_calls) == len(threads.mock_calls) == 2


def test_vietnam_day_legacy_records_and_rotation(setup):
    path, threads, fb, _, _ = setup
    path.write_text(json.dumps({"posted": [
        {"posted_at": "2026-12-13T18:00:00+00:00", "item_id": "1"},
        {"posted_at": NOON.isoformat(), "item_id": "2"}]}))
    run_slot(EVENING, *setup)
    assert not threads.mock_calls
    for n in range(65):
        for now in (NOON, EVENING):
            run_slot(now + timedelta(days=n+1), *setup)
        a, b = json.loads(path.read_text())["posted"][-2:]
        assert a["item_id"] != b["item_id"] and a["kind"] == "photo" and b["kind"] == "reel"


def test_failed_reservation_and_uncertain_facebook(setup):
    path, threads, fb, _, sync = setup
    old = path.read_text()
    sync.side_effect = OSError()
    with pytest.raises(OSError):
        run_slot(NOON, *setup)
    assert not threads.mock_calls
    path.write_text(old)
    sync.side_effect = None
    fb.publish_photo_post.side_effect = TimeoutError()
    with pytest.raises(TimeoutError):
        run_slot(NOON, *setup)
    run_slot(NOON, *setup)
    assert len(threads.mock_calls) == len(fb.mock_calls) == 1
    assert json.loads(path.read_text())["posted"][0]["threads_post_id"] == "tp"


def test_threads_media(monkeypatch):
    monkeypatch.setenv("THREADS_ACCESS_TOKEN", "token")
    monkeypatch.setenv("THREADS_USER_ID", "user")
    t = ThreadsClient()
    t._post = Mock(side_effect=[{"id":str(i)} for i in range(7)])
    t._get = Mock(return_value={"status":"FINISHED"})
    assert t.publish_gallery("post", ["a","b","c"]) == "4"
    assert t._post.call_args_list[3].args[1]["children"] == "0,1,2"
    assert t.publish_video("clip", "video.mp4") == "6"
    assert t._post.call_args_list[5].args[1]["media_type"] == "VIDEO"


def test_catalog_and_slot_boundaries():
    items = load_catalog()
    ids = {i["item_id"] for i in items}
    assert len(ids) == len(items)
    assert not ids.intersection({"50118644502", "55268610540", "50517960460", "45368268856",
                                 "54969254079", "43985130828", "43984830940"})
    for item in items:
        assert 3 <= len(set(item["images"])) == len(item["images"]) <= 4
        assert not item["video"] or item["video"].endswith(".mp4")
        assert "�" not in item["name"]
    from src.mime import select_item
    assert select_item(items, [], NOON - timedelta(hours=1)) is None
    pair = [next(i for i in items if i["video"]), next(i for i in items if not i["video"])]
    assert select_item(pair, [], NOON)[1] == pair[1]
    assert select_item(pair, [], EVENING)[1] == pair[0]


def test_explicit_rejection_retries_facebook_only(setup):
    from src.facebook_client import FacebookAPIRejected
    path, threads, fb, generate, _ = setup
    fb.publish_reel.side_effect = [FacebookAPIRejected("rejected"), "fb-id"]
    with pytest.raises(FacebookAPIRejected):
        run_slot(EVENING, *setup)
    run_slot(EVENING, *setup)
    threads.publish_video.assert_called_once()
    generate.assert_called_once()
    assert json.loads(path.read_text())["posted"][-1]["facebook_post_id"] == "fb-id"


def test_threads_timeout_does_not_skip_facebook_photo(setup):
    path, threads, fb, _, _ = setup
    threads.publish_gallery.side_effect = TimeoutError()
    with pytest.raises(TimeoutError):
        run_slot(NOON, *setup)
    run_slot(NOON, *setup)
    entry = json.loads(path.read_text())["posted"][0]
    assert entry["threads_status"] == "needs_review"
    assert entry["facebook_post_id"] == "fp"
    threads.publish_gallery.assert_called_once()
    fb.publish_photo_post.assert_called_once()
