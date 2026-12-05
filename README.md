# WZSound Patcher Instruction Generator

The WZSound Patcher Instruction program is a program design to make the modification of .brsar files, more specifically WZSound.brsar, much easier to do.
This program is intended to be useful for SSRando by making the patching of the file easier and faster. 
This program can be used to patch WZSound files for both SD and HD (If you have both WZSound files from their respective games.)
It also creates a patch instruction folder for SD which creates a folder of all the rwav files you want to modify along with a file explaining where those rwavs should be patched.


# The following is the steps of how the program operates:

1. Create a Project.
    a. A project folder can be created by either creating a new project or converting a previously modified WZSound.
    b. Creating a new project just creates a folder with the name you give it, to store all future changes.
    c. Converting a project will ask for a modified WZSound (SD or HD — the version is auto-detected from the file size). It detects which sounds changed by comparing each sound's `rwav_data_hash` against the data tables (no original copy needed) and builds a project from them.
    d. You can load any of your projects.

2. Select instruction files to get the sounds you want to edit.
    a. An instruction file is a YAML containing information on which RWAVs from which indexes need to be extracted.
    b. The user can edit or create new instruction files if they wish, or can use the default ones.
        1. The program itself has the ability to create and edit YAMLs.
        2. When you give the WZSound, it will create an "Index" folder which will contain all indexes from WZSound.
        3. You can use the information in that folder to create new instructions.
    c. Instruction files can be created and shared with others.

3. Create a project BRWSD.
    a. A project BRWSD file is a BRWSD file with every RWAV file you want to modify in it.
    b. BRWSD can be modified by BrawlCrate and saved (unlike .brsar files), which makes working on it easy.

4. Patch to SD WZSound.
    a. The sounds are patched by writing the modified RWAV data directly at the byte offsets recorded in the `DataSD` sound table (no searching of the file, no intermediate patch folder). Every identical copy of a sound (its `rwav_hash_matches`) is patched too. A sound is skipped only if the modified RWAV is larger than the original.

5. Patch to HD WZSound.
    a. The same modified RWAVs are patched into the HD WZSound using the offsets from the `DataHD` sound table. Because the offsets come from the data tables, HD patching only needs the HD WZSound (and HD demo files) — it no longer requires the SD files.

## Notes on instruction files

* An instruction key `Index_NNN` selects every sound whose `wzprogram_index` equals `NNN`; the range values under it filter `rwav_audio_number` (e.g. `6 - 18`).
* An instruction key `DemoXX_YY_ZZZ` selects sounds from the demo table `DemoXX_YY`; `ZZZ` is the 0-based rank of that demo's sub-tables and the range values filter `rwav_audio_number`.
* The `DataSD` and `DataHD` folders contain the pre-computed sound tables (offset, size, hash and hash matches for every sound) that drive extraction and patching.
