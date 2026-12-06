# WZSound Patcher Instruction Generator

The WZSound Patcher Instruction program is a program design to make the modification of .brsar files, more specifically WZSound.brsar, much easier to do.
This program is intended to be useful for SSRando by making the patching of the file easier and faster. 
This program can be used to patch WZSound files for both SD and HD (If you have both WZSound files from their respective games.)
A project is a folder of WAV files: the original sounds you picked and the replacements you gave them.


# The following is the steps of how the program operates:

1. Create a Project.
    a. A project folder can be created by either creating a new project or converting a previously modified WZSound.
    b. Creating a new project just creates a folder with the name you give it, to store all future changes.
    c. Converting a project will ask for a modified WZSound (SD or HD — the version is read from the file's header). It detects which sounds changed by comparing each sound's hash with the hashes stored for it in the data table (SD, HD and reduced HD), so no original copy is needed, and builds a project from them. With "Include Demo Folder" ticked it also asks for the folder of modified cutscene (demo) files and does the same for them.
    d. You can load any of your projects.

2. Select instruction files to get the sounds you want to edit.
    a. An instruction file is a YAML containing information on which RWAVs from which indexes need to be extracted.
    b. The user can edit or create new instruction files if they wish, or can use the default ones.
        1. The program can create and edit instruction files: it lists the sounds of every index and of every cutscene file, lets you listen to them, and you tick the ones the instructions should include.
        2. When you give the WZSound, it will create an "Indexes" folder which contains every unique sound of the WZSound as a WAV (and a "Demo" folder for the cutscene files). "Explore Sounds" lists them for listening.
        3. A sound that exists in several places is listed once; ticking it is enough, because patching replaces every copy.
    c. Instruction files can be created and shared with others.

3. Replace sounds.
    a. The sounds a project's instruction files select are listed as soon as an instruction file is moved in or out of the project. Nothing is extracted for this: the originals are played from the `Indexes` and `Demo` folders the sounds were decoded to when the game files were uploaded (a WAV that has gone missing there is decoded again when it is needed).
    b. "Replace" takes any sound file, lets you keep all or part of it, and saves it as a WAV with the same name in `ModifiedWavs`. That WAV is the replacement; nothing else is stored.

4. Patch to SD WZSound.
    a. Each replacement WAV is encoded to an ADPCM RWAV while patching and written at the positions recorded in the `Data` sound table (no searching of the file, no intermediate patch folder). Every identical copy of a sound (its `duplicates`) is patched too, in WZSound and in the cutscene files alike (unless the project disallows cutscenes). The file is rebuilt around the new data, so a replacement can be larger or smaller than the original.

5. Patch to HD WZSound.
    a. The same replacements are patched into the HD WZSound using the HD positions from the same table, so HD patching only needs the HD WZSound (and HD demo files) — it does not require the SD files.

## Notes on instruction files

* An instruction key `Index_NNNN` selects every sound whose `wzprogram_index` equals `NNNN`; the range values under it filter the sound's SD audio number, `rwav_audio_number_sd` (e.g. `6 - 18`). HD shifts some of its own numbers (`rwav_audio_number_hd`); instructions always use the SD ones.
* An instruction key `DemoXX_YY_ZZZZ` selects sounds from the demo table `DemoXX_YY`; `ZZZZ` is the 0-based rank of that demo's sub-tables and the range values filter the audio number.
* The `Data` folder contains the pre-computed sound tables that drive extraction and patching: one entry per sound with its offset, size and hash in SD, HD and the size-reduced HD, plus its duplicates: the other entries with the same audio, listed by file (`{'WZSound': [ids], 'Demo05_01': [ids]}`), since about half of the cutscene sounds are copies of WZSound sounds. Each sound is kept as a WAV once: `Indexes` has WZSound's, and `Demo` only the cutscene sounds WZSound does not have. `build_sound_tables.py` writes them; the reduced-HD values come from this program's encoder, so they are rebuilt with that script whenever the encoder's output changes.
