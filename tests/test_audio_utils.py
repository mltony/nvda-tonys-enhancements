"""Test audio session notification listener behavior without requiring a running NVDA."""

import importlib.util
import sys
import threading
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch


class _AudioSessionNotification:
	pass


class _AudioSessionEvents:
	pass


class _CommandCallback:
	def __init__(self):
		self._lock = threading.Lock()
		self._audioSessionEventListeners = set()
		self.onSessionUpdate = Mock()
		self.onSessionTerminated = Mock()


class _FakeSession:
	def __init__(self, pid):
		self.ProcessId = pid
		self.Process = None
		self.register_notification = Mock()


class TestAudioSessionNotificationListener(unittest.TestCase):
	def setUp(self):
		logHandler = ModuleType("logHandler")
		logHandler.log = Mock()
		audiopolicy = ModuleType("pycaw.api.audiopolicy")
		audiopolicy.IAudioSessionManager2 = type("IAudioSessionManager2", (), {})
		audiopolicy.IAudioSessionControl2 = type("IAudioSessionControl2", (), {})
		callbacks = ModuleType("pycaw.callbacks")
		callbacks.AudioSessionNotification = _AudioSessionNotification
		callbacks.AudioSessionEvents = _AudioSessionEvents
		pycawUtils = ModuleType("pycaw.utils")
		pycawUtils.AudioSession = type("AudioSession", (), {})
		pycawUtils.AudioUtilities = SimpleNamespace(GetAudioSessionManager=Mock())
		comtypes = ModuleType("comtypes")
		comtypes.COMError = type("COMError", (Exception,), {})
		globalVars = ModuleType("globalVars")
		globalVars.appPid = 1234
		displayString = ModuleType("utils.displayString")
		displayString.DisplayStringEnum = type("DisplayStringEnum", (), {})
		utils = ModuleType("utils")
		utils.displayString = displayString
		dependencies = {
			"logHandler": logHandler,
			"pycaw": ModuleType("pycaw"),
			"pycaw.api": ModuleType("pycaw.api"),
			"pycaw.api.audiopolicy": audiopolicy,
			"pycaw.callbacks": callbacks,
			"pycaw.utils": pycawUtils,
			"comtypes": comtypes,
			"globalVars": globalVars,
			"utils": utils,
			"utils.displayString": displayString,
		}
		path = (
			Path(__file__).resolve().parents[1]
			/ "addon/globalPlugins/tonysEnhancements/audio/utils.py"
		)
		spec = importlib.util.spec_from_file_location("_audio_utils_under_test", path)
		module = importlib.util.module_from_spec(spec)
		with patch.dict(sys.modules, dependencies):
			spec.loader.exec_module(module)
		self.module = module
		self.callback = _CommandCallback()
		self.listener = module._AudioSessionNotificationListener(self.callback)

	def test_main_thread_registers_session_notification(self):
		session = _FakeSession(pid=5678)

		self.listener.on_session_created(session)

		session.register_notification.assert_called_once()
		self.assertEqual(len(self.callback._audioSessionEventListeners), 1)
		self.callback.onSessionUpdate.assert_called_once_with(session)

	def test_worker_thread_skips_session_notification_but_updates_volume(self):
		session = _FakeSession(pid=5678)
		error = []

		def run():
			try:
				self.listener.on_session_created(session)
			except Exception as exc:
				error.append(exc)

		thread = threading.Thread(target=run)
		thread.start()
		thread.join()

		self.assertEqual(error, [])
		session.register_notification.assert_not_called()
		self.assertEqual(len(self.callback._audioSessionEventListeners), 0)
		self.callback.onSessionUpdate.assert_called_once_with(session)
