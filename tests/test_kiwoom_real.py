"""키움 조회 · 그림자 매매는 실전 서버로만 붙는다(팀 8 launch F2). 키 · 망 없이 돈다."""
import contextlib
import io
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "collect"))
import kiwoom_real as KR            # noqa: E402
from live import shadow as SH       # noqa: E402


class Sel:
    def __init__(self, mode):
        self.mode = mode


class Refusal(unittest.TestCase):
    def test_real_passes_and_demo_is_refused(self):
        self.assertIsNone(KR.refusal("real", allow=False))
        self.assertIn("실전 서버가 아님", KR.refusal("demo", allow=False))
        self.assertIn("auth switch", KR.refusal("demo", allow=False))
        self.assertIn("모의", KR.refusal("demo", allow=False))
        self.assertIsNotNone(KR.refusal("", allow=False))                       # 모르는 값도 거절한다
        self.assertIsNone(KR.refusal("demo", allow=True))                       # 일부러 붙을 때만

    def test_env_switch(self):
        with mock.patch.dict(os.environ, {"KIWOOM_ALLOW_DEMO": "1"}):
            self.assertIsNone(KR.refusal("demo"))
        with mock.patch.dict(os.environ, {"KIWOOM_ALLOW_DEMO": "0"}):
            self.assertIsNotNone(KR.refusal("demo"))

    def test_need_real_exits_3_on_demo_and_passes_on_real(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("KIWOOM_ALLOW_DEMO", None)
            self.assertEqual(KR.need_real(lambda: Sel("real")), "real")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as e:
                KR.need_real(lambda: Sel("demo"))
            self.assertEqual(e.exception.code, 3)
            self.assertIn("!! 키움 등록이 실전 서버가 아님", err.getvalue())

    def test_need_real_leaves_missing_setup_to_the_client(self):
        def boom():
            raise RuntimeError("등록된 계좌 없음")
        self.assertIsNone(KR.need_real(boom))                                   # 등록이 없으면 여기서 가르지 않는다(get_client가 알린다)


class ShadowServer(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        os.environ.pop("KIWOOM_ALLOW_DEMO", None)

    def tearDown(self):
        self.env.stop()

    def test_default_profile_must_be_real(self):
        self.assertIsNone(SH.server_refusal("", lambda: Sel("real")))
        self.assertIn("실전 서버가 아님", SH.server_refusal("", lambda: Sel("demo")))

    def test_explicit_mode_is_deliberate(self):
        self.assertIsNone(SH.server_refusal("demo", lambda: Sel("demo")))

    def test_broken_sdk_is_not_decided_here(self):
        def boom():
            raise RuntimeError("x")
        self.assertIsNone(SH.server_refusal("", boom))

    def test_live_exits_3_before_touching_anything(self):
        class A:
            mode, test = "", True
        out = io.StringIO()
        with mock.patch.object(SH, "server_refusal", return_value="키움 등록이 실전 서버가 아님(시험)"), \
                mock.patch.object(SH.os, "makedirs", side_effect=AssertionError("붙기 전에 끝나야 한다")), \
                contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as e:
            SH.live(A(), [], [])
        self.assertEqual(e.exception.code, 3)
        self.assertIn("!! ", out.getvalue())


if __name__ == "__main__":
    unittest.main()
