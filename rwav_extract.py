import os
import struct
import yaml
import time
from collections import defaultdict
import hashlib

from PySide6.QtWidgets import QApplication

import wzsound_data as wd


def _progress_callback(progress_ui, label="Extracting"):
    """Build a progress callback for wzsound_data from a Qt progress UI."""
    if progress_ui is None:
        return None

    def _cb(done, total, name):
        percent = int((done / total) * 100) if total else 0
        progress_ui.progressBar.setValue(percent)
        if hasattr(progress_ui, "label_status"):
            progress_ui.label_status.setText(f"{label}: {name}")
        QApplication.processEvents()

    return _cb

def delete_duplicate_rwavs(output_folder, progress_ui=None, cancel_flag=None):
    seen = {}
    duplicates_to_delete = []
    all_files = [f for f in os.listdir(output_folder) if f.endswith(".rwav")]
    total = len(all_files)
    processed = 0
    removed = 0

    for filename in all_files:
        if cancel_flag and cancel_flag.get("cancelled"):
            print("Duplicate cleanup cancelled by user.")
            return

        file_path = os.path.join(output_folder, filename)
        with open(file_path, 'rb') as f:
            data = f.read()
            hash_digest = hashlib.md5(data).hexdigest()

            if hash_digest in seen:
                duplicates_to_delete.append(file_path)
            else:
                seen[hash_digest] = filename

        processed += 1
        if progress_ui:
            percent = int((processed / total) * 100)
            progress_ui.progressBar.setValue(percent)
            if hasattr(progress_ui, "label_status"):
                progress_ui.label_status.setText(f"Checking for duplicates: {filename}")
            QApplication.processEvents()

    for file_path in duplicates_to_delete:
        try:
            os.remove(file_path)
            removed += 1
        except PermissionError:
            print(f"Could not delete (locked): {os.path.basename(file_path)}")

def parse_instruction_value(value):
  if value == 'All':
    return 'All'
  if '-' in value:
    start, end = map(int, value.split('-'))
    return list(range(start, end + 1))
  return [int(value)]


def normalize_rwav_payload(extracted_data, trailer_scan_window=0x100):
    """Normalize extracted RWAV bytes to avoid over-read artifacts.

    - If a second RWAV header appears near the end, trim from that header onward.
    - Rewrite the RWAV size field to match the normalized byte length.
    """
    if not extracted_data or len(extracted_data) < 12:
        return extracted_data

    # Trim trailing embedded RWAV headers that indicate accidental overlap.
    while True:
        trailing_header_offset = extracted_data.rfind(b'RWAV', 4)
        if trailing_header_offset == -1:
            break

        bytes_from_tail = len(extracted_data) - trailing_header_offset
        if bytes_from_tail > trailer_scan_window:
            break

        extracted_data = extracted_data[:trailing_header_offset]
        if len(extracted_data) < 12:
            break

    if len(extracted_data) < 12:
        return extracted_data

    # RWAV total size lives at offset 0x08 in big-endian format.
    updated_size = len(extracted_data)
    extracted_data = (
        extracted_data[:8]
        + struct.pack(">I", updated_size)
        + extracted_data[12:]
    )

    return extracted_data

def extract_rwav_from_instructions(
    working_directory, project_folder, instructions, target_path, output="UnmodifiedRwavsSD",
    progress_ui=None, cancel_flag=None
):
    index_folder = target_path
    output_folder = os.path.join(working_directory, "Projects", project_folder, output)
    os.makedirs(output_folder, exist_ok=True)

    # Delete existing .rwav files
    for f in os.listdir(output_folder):
        if f.endswith(".rwav"):
            os.remove(os.path.join(output_folder, f))

    def get_matching_brwsd_files(index_key: str) -> list[str]:
        key_lower = index_key.lower()

        # Demo style: Demo03_01_001 -> match Demo03_01_001_*.brwsd
        if key_lower.startswith("demo"):
            prefix = f"{index_key}_"
            return [
                fn for fn in os.listdir(index_folder)
                if fn.startswith(prefix) and fn.lower().endswith(".brwsd")
            ]

        # Old style: Index_006 -> match Index_006_*.brwsd
        if key_lower.startswith("index_"):
            try:
                index_number = index_key.split("_")[1].zfill(3)
            except Exception:
                return []

            prefix = f"Index_{index_number}_"
            return [
                fn for fn in os.listdir(index_folder)
                if fn.startswith(prefix) and fn.lower().endswith(".brwsd")
            ]

        return []

    # Count work items for progress
    total_items = sum(len(get_matching_brwsd_files(k)) for k in instructions.keys())
    if total_items == 0:
        total_items = 1

    processed = 0

    for index_key, rule_list in instructions.items():
        matching_files = get_matching_brwsd_files(index_key)
        if not matching_files:
            continue

        for file_name in matching_files:
            if cancel_flag and cancel_flag.get("cancelled"):
                print("Extraction cancelled by user.")
                return

            full_path = os.path.join(index_folder, file_name)
            with open(full_path, 'rb') as f:
                data = f.read()

            rwav_offsets = []
            pos = 0
            while pos < len(data):
                pos = data.find(b'RWAV', pos)
                if pos == -1:
                    break
                rwav_offsets.append(pos)
                pos += 4

            if not rwav_offsets:
                processed += 1
                continue

            extract_indices = set()
            for rule in rule_list:
                if rule == 'All':
                    # NOTE: your original code uses 1..N here. Kept as-is.
                    extract_indices = set(range(1, len(rwav_offsets) + 1))
                    break
                extract_indices.update(i + 1 for i in parse_instruction_value(rule))

            for i, offset in enumerate(rwav_offsets):
                audio_number = i + 1
                if audio_number not in extract_indices:
                    continue

                size_offset = offset + 8
                if size_offset + 4 > len(data):
                    continue

                rwav_size = struct.unpack(">I", data[size_offset:size_offset + 4])[0]

                # RWAV chunks are 16-byte aligned; discard impossible low nibble.
                if rwav_size & 0xF:
                    rwav_size &= ~0xF

                if rwav_size <= 0:
                    continue

                max_size_available = len(data) - offset
                if rwav_size > max_size_available:
                    rwav_size = max_size_available

                extracted_data = data[offset:offset + rwav_size]
                extracted_data = normalize_rwav_payload(extracted_data)

                if len(extracted_data) < 12:
                    continue

                if index_key.lower().startswith("demo"):
                    # If we’re only extracting a single RWAV (common demo case),
                    # name it exactly: Demo03_01_001.rwav
                    if len(extract_indices) == 1 and len(rwav_offsets) == 1:
                        out_filename = f"{index_key}.rwav"
                    else:
                        # Otherwise suffix to avoid overwrites if multiple RWAVs extracted
                        out_filename = f"{index_key}_{str(audio_number - 1).zfill(3)}.rwav"
                else:
                    index_number = index_key.split("_")[1].zfill(3)
                    out_filename = f"Audio_{index_number}_{str(audio_number - 1).zfill(3)}.rwav"

                out_path = os.path.join(output_folder, out_filename)

                with open(out_path, 'wb') as out_f:
                    out_f.write(extracted_data)

            processed += 1
            if progress_ui:
                progress = int((processed / total_items) * 100)
                progress_ui.progressBar.setValue(progress)
                if hasattr(progress_ui, "label_status"):
                    progress_ui.label_status.setText(f"Extracting: {file_name}")
                QApplication.processEvents()

def parse_range(value):
    if isinstance(value, int):
        return [value]
    if isinstance(value, str):
        if '-' in value:
            start, end = map(int, value.split('-'))
            return list(range(start, end + 1))
        else:
            return [int(value)]
    return []

def compress_range(nums):
    if 'All' in nums:
        return ['All']
    nums = sorted(set(nums))
    ranges = []
    start = end = nums[0]

    for n in nums[1:]:
        if n == end + 1:
            end = n
        else:
            if start == end:
                ranges.append(str(start))
            else:
                ranges.append(f"{start} - {end}")
            start = end = n

    # Append last
    if start == end:
        ranges.append(str(start))
    else:
        ranges.append(f"{start} - {end}")

    return ranges

def sanitize_yaml_tabs(path):
    with open(path, 'r') as f:
        lines = f.readlines()

    # Replace tabs with 4 spaces
    lines = [line.replace('\t', '    ') for line in lines]

    with open(path, 'w') as f:
        f.writelines(lines)


def merge_yaml_rules(filepath, filenames, allow_cutscenes=None):
    merged = defaultdict(set)

    for raw_name in filenames:
        clean_name = raw_name.replace(" ", "_") + ".yaml"
        full_path = os.path.join(filepath, "Instructions", clean_name)

        if not os.path.exists(full_path):
            print(f"Warning: {clean_name} not found at {full_path}")
            continue

        sanitize_yaml_tabs(full_path)
        with open(full_path, 'r') as f:
            data = yaml.safe_load(f) or {}

        for key, values in data.items():
            if allow_cutscenes is False and str(key).strip().lower().startswith("demo"):
                continue

            if 'All' in values:
                merged[key] = {'All'}
            elif 'All' not in merged[key]:
                for v in values:
                    merged[key].update(parse_range(v))

    # Compress into ranges
    final_merged = {}
    for key, values in merged.items():
        final_merged[key] = compress_range(values)

    # Sort Index_# keys by number
    final_sorted = dict(sorted(
        final_merged.items(),
        key=lambda x: int(x[0].split('_')[1])
    ))
    return final_sorted


def read_project_instructions(filepath, folder_name):
    # Build the path to instructions.yaml
    instructions_path = os.path.join(filepath, "Projects", folder_name, "instructions.yaml")

    # Check if the file exists
    if not os.path.exists(instructions_path):
        print(f"File not found: {instructions_path}")
        return []

    # Read and return the YAML content
    try:
        with open(instructions_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
            return data if isinstance(data, list) else []
    except Exception as e:
        print(f"Error reading {instructions_path}: {e}")
        return []

def setup_extraction(working_directory, current_project, allow_cutscenes=None, progress_ui=None, cancel_flag=None):
    """Extract the original (unmodified) RWAVs for the project, SD version.

    Data-driven: instead of searching the index files, the sound table in
    ``DataSD`` tells us the exact byte offset/size of every selected sound,
    which is read directly from ``ProgramData/WZSound.brsar`` (and the demo
    ``.brsar`` files for ``Demo`` keys).
    """
    entries = read_project_instructions(working_directory, current_project)
    instructions = merge_yaml_rules(working_directory, entries, allow_cutscenes)

    program_data = os.path.join(working_directory, "ProgramData")
    wzsound_path = os.path.join(program_data, "WZSound.brsar")
    demo_dir = os.path.join(program_data, "demo")
    output_folder = os.path.join(working_directory, "Projects", current_project, "UnmodifiedRwavsSD")

    if progress_ui:
        progress_ui.generated_text.setText("Extracting RWAVs (SD)...")
        progress_ui.progressBar.setValue(0)
        QApplication.processEvents()

    wd.extract_unmodified(
        "SD",
        instructions,
        wzsound_path,
        demo_dir,
        output_folder,
        progress_cb=_progress_callback(progress_ui, "Extracting (SD)"),
        cancel=cancel_flag,
    )

def setup_extraction_converted(working_directory, current_project, version="SD", allow_cutscenes=True, progress_ui=None, cancel_flag=None):
    """Build UnmodifiedRwavsSD + ModifiedRwavs for a converted project.

    Works for SD or HD.  ``ModifiedRwavs`` is read from the user's imported
    WZSound.  ``UnmodifiedRwavsSD`` (which also holds the manifest that both
    patch buttons read) is read from the matching original in ProgramData when
    available, otherwise it falls back to the imported file so conversion still
    works without the original.
    """
    if progress_ui:
        progress_ui.generated_text.setText("Extracting RWAVs (Converted)...")
        progress_ui.progressBar.setValue(0)
        QApplication.processEvents()

    entries = read_project_instructions(working_directory, current_project)
    instructions = merge_yaml_rules(working_directory, entries, allow_cutscenes=allow_cutscenes)

    project_dir = os.path.join(working_directory, "Projects", current_project)
    input_wzsound = os.path.join(project_dir, f"InputWZSound{version}", "WZSound.brsar")
    modified_path = os.path.join(project_dir, "ModifiedRwavs")
    unmodified_path = os.path.join(project_dir, "UnmodifiedRwavsSD")

    program_data = os.path.join(working_directory, "ProgramData")
    if version == "HD":
        original_wzsound = os.path.join(program_data, "WZSoundHD.brsar")
        demo_dir = os.path.join(program_data, "demoHD")
    else:
        original_wzsound = os.path.join(program_data, "WZSound.brsar")
        demo_dir = os.path.join(program_data, "demo")

    # Baseline: prefer the real original; fall back to the imported file.
    baseline_source = original_wzsound if os.path.isfile(original_wzsound) else input_wzsound
    wd.extract_unmodified(
        version,
        instructions,
        baseline_source,
        demo_dir,
        unmodified_path,
        progress_cb=_progress_callback(progress_ui, "Extracting baseline"),
        cancel=cancel_flag,
    )

    # The user's edits come from the imported WZSound.
    wd.extract_unmodified(
        version,
        instructions,
        input_wzsound,
        demo_dir,
        modified_path,
        progress_cb=_progress_callback(progress_ui, "Extracting edits"),
        cancel=cancel_flag,
    )

    # Keep only edits that have a matching baseline slot.
    try:
        unmodified_files = set(os.listdir(unmodified_path))
        for filename in os.listdir(modified_path):
            if filename.lower().endswith(".rwav") and filename not in unmodified_files:
                os.remove(os.path.join(modified_path, filename))
    except OSError as e:
        print(f"[ERROR] During cleanup of ModifiedRwavs: {e}")

    if progress_ui:
        progress_ui.generated_text.setText("Converted extraction complete.")
        progress_ui.progressBar.setValue(100)
        QApplication.processEvents()


def adjust_instructions_for_extras(instructions: dict) -> dict:
    # Map of Index_XYZ to list of extra RWAVs to remove
    extras = {
        "Index_013": [158, 192],
        "Index_025": [159, 193],
    }

    adjusted = {}

    for key, ranges in instructions.items():
        extra_list = extras.get(key, [])
        if not extra_list:
            adjusted[key] = ranges
            continue

        flattened = []

        # Flatten all ranges into a list of integers
        for r in ranges:
            if isinstance(r, int):
                flattened.append(r)
            elif isinstance(r, str) and " - " in r:
                start, end = map(int, r.split(" - "))
                flattened.extend(range(start, end + 1))
            else:
                flattened.append(int(r))

        flattened = sorted(flattened)
        new_values = []

        for i, val in enumerate(flattened):
            # Skip if val is one of the extras
            if val in extra_list:
                continue

            # Count how many extras came before this value
            offset = sum(1 for e in extra_list if e <= val)
            new_values.append(val + offset)

        # Re-group into ranges
        grouped = []
        if new_values:
            start = prev = new_values[0]
            for val in new_values[1:]:
                if val == prev + 1:
                    prev = val
                else:
                    if start == prev:
                        grouped.append(start)
                    else:
                        grouped.append(f"{start} - {prev}")
                    start = prev = val
            # Add final group
            if start == prev:
                grouped.append(start)
            else:
                grouped.append(f"{start} - {prev}")

        adjusted[key] = grouped

    return adjusted

def setup_extraction_HD(working_directory, current_project, allow_cutscenes=True, progress_ui=None, cancel_flag=None):
    """Extract the original (unmodified) RWAVs for the project, HD version.

    Data-driven and independent of the SD files: the sound table in ``DataHD``
    provides the HD byte offsets/sizes, read directly from
    ``ProgramData/WZSoundHD.brsar`` (and ``ProgramData/demoHD`` for ``Demo``
    keys).  The HD-specific ``adjust_instructions_for_extras`` offsetting is no
    longer needed because the HD table already uses HD numbering.
    """
    entries = read_project_instructions(working_directory, current_project)
    instructions = merge_yaml_rules(working_directory, entries, allow_cutscenes=allow_cutscenes)

    program_data = os.path.join(working_directory, "ProgramData")
    wzsound_path = os.path.join(program_data, "WZSoundHD.brsar")
    demo_dir = os.path.join(program_data, "demoHD")
    output_folder = os.path.join(working_directory, "Projects", current_project, "UnmodifiedRwavsHD")

    if progress_ui and hasattr(progress_ui, "generated_text"):
        progress_ui.generated_text.setText("Extracting RWAVs (HD)...")
        if hasattr(progress_ui, "progressBar"):
            progress_ui.progressBar.setValue(0)
        QApplication.processEvents()

    wd.extract_unmodified(
        "HD",
        instructions,
        wzsound_path,
        demo_dir,
        output_folder,
        progress_cb=_progress_callback(progress_ui, "Extracting (HD)"),
        cancel=cancel_flag,
    )
