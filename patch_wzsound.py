import os

from PySide6.QtWidgets import QApplication

import wav_project as wp


def apply_wzsound_patch(working_directory, project_name, progress_ui=None, cancel_flag=None):
	"""Apply the SD patch using the pre-encoded ModifiedRwavs + instruction file.

	Each enabled sound's ADPCM rwav is written at every byte location listed for
	SD in ``ModifiedRwavs/patch_instructions_SD.txt``.
	"""
	programdata_dir = os.path.join(working_directory, "ProgramData")
	source_wzsound = wp.wzsound_source_path(working_directory, "SD")
	demo_dir = wp.demo_source_dir(working_directory, "SD")

	project_dir = os.path.join(working_directory, "Projects", project_name)

	target_root = os.path.join(project_dir, "ModifiedWZSoundSD")
	out_wzsound = os.path.join(target_root, "WZSound.brsar")
	out_demo_dir = os.path.join(target_root, "demo")

	if not os.path.isfile(source_wzsound):
		print(f"[ERROR] Missing source file: {source_wzsound}")
		return False

	if not wp.load_modified_manifest(project_dir):
		print("[ERROR] No replaced sounds found.")
		return False

	os.makedirs(target_root, exist_ok=True)

	summary = wp.patch_from_instructions_anysize(
		"SD",
		project_dir,
		source_wzsound,
		demo_dir,
		out_wzsound,
		out_demo_dir=out_demo_dir,
		progress_cb=_progress_callback(progress_ui),
		cancel=cancel_flag,
	)

	if cancel_flag and cancel_flag.get("cancelled"):
		print("[CANCELLED] Patch operation aborted by user.")
		return False

	print(f"[SUCCESS] SD patch applied: {summary['patched']} sound(s) at "
		  f"{summary['locations']} location(s). Output:\n{target_root}")
	return True


def _progress_callback(progress_ui):
	if progress_ui is None:
		return None

	def _cb(done, total, name):
		percent = int((done / total) * 100) if total else 0
		progress_ui.progressBar.setValue(percent)
		if hasattr(progress_ui, "label_status"):
			progress_ui.label_status.setText(f"Patching: {name}")
		QApplication.processEvents()

	return _cb
