import struct

import pytest
from gateway_logger.frame_codec import DecodedFrame, evaluate_frame


def build_frame(*, msg_type=1, temperature_raw=2740):
    header = struct.pack("<HBBI", 1, 1, 1, 5)
    data = struct.pack("<BBhHIH", msg_type, 0, temperature_raw, 4500, 100000, 3300)
    return header + data


@pytest.mark.parametrize("length", [0, 19, 21, 27, 29])
def test_rejects_a_frame_with_a_wrong_length(length):
    frame = (build_frame() + b"\x00" * 9)[:length]

    decoded, reason = evaluate_frame(frame, "none")

    assert reason == "length"
    assert decoded == DecodedFrame()


def test_rejects_an_unknown_message_type_but_keeps_the_fields():
    frame = build_frame(msg_type=7)

    decoded, reason = evaluate_frame(frame, "none")

    assert reason == "msg_type"
    assert decoded.msg_type == 7
    assert decoded.temperature_c == pytest.approx(27.40)
    assert decoded.node_id == 1


@pytest.mark.parametrize("auth", ["bad_tag", "replay"])
def test_rejects_a_frame_with_a_failed_auth_result(auth):
    frame = build_frame()

    decoded, reason = evaluate_frame(frame, auth)

    assert reason == auth
    if auth == "bad_tag":
        assert decoded.node_id == 1
        assert decoded.temperature_c == pytest.approx(27.40)
    else:
        assert decoded.node_id == 1
        assert decoded.temperature_c == pytest.approx(27.40)


@pytest.mark.parametrize("auth", ["none", "ok"])
def test_accepts_a_frame_with_a_positive_auth_result(auth):
    frame = build_frame()

    decoded, reason = evaluate_frame(frame, auth)

    assert reason == ""
    assert decoded.node_id == 1


def test_length_wins_over_a_bad_tag():
    frame = build_frame()[:19]

    decoded, reason = evaluate_frame(frame, "bad_tag")

    assert reason == "length"
    assert decoded == DecodedFrame()


def test_bad_tag_wins_over_an_unknown_message_type():
    frame = build_frame(msg_type=7)

    decoded, reason = evaluate_frame(frame, "bad_tag")

    assert reason == "bad_tag"
    assert decoded.msg_type == 7
    assert decoded.node_id == 1


def test_bad_tag_decodes_frame_fields():
    frame = build_frame()

    decoded, reason = evaluate_frame(frame, "bad_tag")

    assert reason == "bad_tag"
    assert decoded.node_id == 1
    assert decoded.hop_count == 1
    assert decoded.epoch == 1
    assert decoded.counter == 5
    assert decoded.msg_type == 1
    assert decoded.temperature_c == pytest.approx(27.40)


@pytest.mark.parametrize(
    "frame, auth",
    [
        (build_frame() + b"\x00" * 8, "none"),
        (build_frame(), "ok"),
        (build_frame(), "bad_tag"),
    ],
)
def test_does_not_reject_an_auth_length_contradiction(frame, auth):
    decoded, reason = evaluate_frame(frame, auth)

    assert reason == ("bad_tag" if auth == "bad_tag" else "")
    if auth == "bad_tag":
        assert decoded.node_id == 1
        assert decoded.temperature_c == pytest.approx(27.40)
    else:
        assert decoded.node_id == 1
