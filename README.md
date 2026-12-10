# WZSound Patcher Instruction Generator

The WZSound Patcher Instruction program is a program design to make the modification of .brsar files, more specifically WZSound.brsar, much easier to do.
This program is intended to be useful for SSRando by making the patching of the file easier and faster. 
This program can be used to patch WZSound files for both SD and HD (If you have both WZSound files from their respective games.)
A project is a folder of WAV files: the original sounds you picked and the replacements you gave them.


# The following is the steps of how the program operates:

1. Create a Project.
    a. A project folder can be created by either creating a new project or converting a previously modified WZSound.
    b. Creating a new project just creates a folder with the name you give it, to store all future changes.
    c. Converting a project will ask for a modified WZSound (SD or HD — the version is read from the file's header). It detects which sounds changed by comparing each sound's hash with the hashes stored for it in the data table (SD, HD and reduced HD), so no original copy is needed, and builds a project from them. The folder of modified cutscene (demo) files can be submitted along with it and is handled the same way; without it the project starts with cutscene instructions disallowed.
        1. A WZSound patched by this program carries its project's name and instructions (see "Project information in a patched WZSound"). The project is then named after it (with a number added, 2, 3, 4..., when a project already has that name) and gets the same standard instructions again; a new instruction file is only made for changed sounds those do not select. Names are only asked for when the file does not give them: an instruction file name when the project had instructions of its own, and both names for a WZSound without the information.
    d. You can load any of your projects. The one you opened last is at the top of the list and selected to begin with.

2. Select instruction files to get the sounds you want to edit.
    a. An instruction file is a YAML containing information on which RWAVs from which indexes need to be extracted.
    b. The user can edit or create new instruction files if they wish, or can use the default ones.
        1. The program can create and edit instruction files: it lists the sounds of every index and of every cutscene file, lets you listen to them, and you tick the ones the instructions should include.
        2. When you give the WZSound, it will create an "Indexes" folder which contains every unique sound of the WZSound as a WAV (and a "Demo" folder for the cutscene files). "Explore Sounds" lists them for listening.
            * An uploaded WZSound or cutscene folder is checked first: every sound in it is hashed and compared with the hash the `Data` tables hold for that version (SD files against the SD hashes, HD files against the HD ones). Files of the other version are refused as a version mismatch; if only some sounds differ you are warned and can use the files anyway or cancel. A file whose sounds have been moved or resized (already patched, or size-reduced) cannot be used.
        3. A sound that exists in several places is listed once; ticking it is enough, because patching replaces every copy.
    c. Instruction files can be created and shared with others.
    d. "Extract Instructions" writes the original sounds of every instruction file as WAVs to `Instructions/Sounds/<instruction name>`, named as they are in a project. Extracting again updates the folders (WAVs of sounds an instruction no longer selects are removed).

3. Replace sounds.
    a. The sounds a project's instruction files select are listed as soon as an instruction file is moved in or out of the project. Nothing is extracted for this: the originals are played from the `Indexes` and `Demo` folders the sounds were decoded to when the game files were uploaded (a WAV that has gone missing there is decoded again when it is needed).
    b. "Replace" shows the project's Sound Bank in place of the list of sounds, to make the replacement of the selected sound from: sound files you add with "Add Sound Effects to Sound Bank" (they are copied to the project's `SoundBank` folder and listed by file name; many types of sound file are accepted). There "Modified" plays the Sound Bank sound you click and "Original" still plays the sound being replaced, so sounds can be listened to before one is chosen. "Edit Clips" there adds the selected Sound Bank sound as a clip (if it is not one yet) and goes on to the clips; "Back" returns without replacing.
        1. "Add Dropdown" makes a named dropdown in the Sound Bank (a subfolder of `SoundBank` with that name) to keep sounds together. Sounds of the Sound Bank are dragged onto a dropdown to put them in it, and below the dropdowns to take them out; Ctrl-click and Shift-click mark several sounds to drag at once. Deleting a dropdown keeps its sounds: they move out into the `SoundBank` folder itself. A dropdown says how many of its sounds are clips ("2 Clips"), also while it is closed.
        2. "Add Clip" adds the selected Sound Bank sound as a clip instead of replacing with it right away (on a sound that is a clip the button says "Remove Clip"); the clips show their number among the sounds in the list. "Edit Clips" lists the clips, above two panels: "Original Sound" plays the sound being replaced as the game has it, to compare with, and "Replacement Sound" has the effects and plays what the clips make (only one of the two plays at a time); between the two is the volume of the replacement, compared with the original. There the clips are put in order (drag, or Move Up / Move Down), trimmed one by one and removed, Play plays all of them in order as trimmed, and "Use Clips" joins them into one replacement. "Add Silence" puts a silence after the selected clip (half a second; click it and drag the end of the bar to make it anything up to five seconds). "Add Fade" puts a fade after the selected clip. A fade is no sound, and the list names it by its place. "Fade Between" two clips fades them into each other: the clip ahead of it gets quieter while the clip after it gets louder, both at the same time. For that long the two are heard together (the second starts that long before the first ends), so the result is shorter by the length of the fade; two half-second clips with a fade of 0.4s between them make 0.6s. It is a quarter of a second to begin with and can be made as long as both clips together. A fade longer than the shorter of the two clips has all of that clip inside it (it fades from its start to its end and is only heard while the other one plays), and the longer clip fades for as long as the fade is, up to all of it; the result is then as long as the longer clip. "Fade In" at the top of the list fades the first clip in and "Fade Out" at the bottom fades the last clip out; those change no length. Clicked, a fade has a bar of its own: the two clips side by side, each as long as it is and in its colour, with a line where they meet and a grip on each side of it. The fade is between the two grips, drawn as one slope from the first to the second; each grip goes as far as the end of its clip, and neither goes past the line. A silence is faded like a clip. "Add Clips", above "Remove Clip", and "Back", next to "Use Clips", go back to the Sound Bank keeping the clips as they were left; so does the Escape key. Clips with different sample rates or channel counts are joined at the highest rate and with the most channels among them.
        3. Each Sound Bank sound shows how many of the project's sounds are currently made from it ("Used 2"). How each replacement was made is kept in the project's `_sound_bank_uses.json`: for every project sound made on the Sound Bank its clips in order (the Sound Bank sound and the part of it that was kept, or a silence or a fade and its length) and how much of each effect there was, along with the volume option. Opening the Sound Bank on such a sound adds those clips again, trimmed and with the effects as they were, so it can be changed instead of made anew; a clip whose sound has left the Sound Bank is left out. Entries written by earlier versions only name the sounds: those are added as whole clips. A project sound without an entry was not made on the Sound Bank. Hovering a sound in the project's list tells which Sound Bank sounds it was replaced with ("Sound not replaced" when it has no replacement).
    c. The clips are trimmed and put together where the list was: a list of the clips, the effects, a bar that shows the selected clip with the part that is kept in the colour of that clip (drag either end of that part to cut the sound shorter, and its middle to move it), a player for what will be used (its seek bar is purple while the first clip plays, yellow for the second, purple again for the third and so on, a colour fading where its clip does), and "Back" and "Use Clips". "Use Clips" saves the result as a WAV with the name of the sound in `ModifiedWavs`: that WAV is the replacement. The list of sounds is back once you pick one of the two, or when the project's sounds change. The effects are a slider each for how much of it; all start at nothing. "Muffle" makes the replacement sound as if heard under water: a steep low-pass filter, at 600 Hz with the slider at 100% and higher the lower it is set (up to 12 kHz; none at 0%), after which the sound is turned up to be as loud as it was, as far as that goes without clipping. "Echo" repeats the sound every quarter of a second, quieter each time; the repeats go on past the end of the sound, so the replacement becomes up to 1.75 s longer, and a higher slider makes them louder and more numerous. Both apply to all of the clips joined together. The volume is one of three options: "Normal DB" leaves the replacement as loud as it is; "Match AVG DB" turns it up or down until its average level (RMS over the whole sound, silences included) is that of the original sound; "Match Peak DB" does so until its highest peak is that of the original. That is done last, after the effects. A replacement whose peaks reach full scale before its average is that of the original is turned up further with "Match AVG DB" all the same, its peaks held just under full scale by a limiter (the volume comes down over a fiftieth of a second ahead of a peak and up again after it, so nothing clips and the sound gets more even); it is driven at most 24 dB past full scale, beyond which it stays quieter than the original. Both take the original sound: without it only "Normal DB" can be chosen. Only the replacement is changed, not the sound files it came from. The option a replacement starts on is the setting "Default DB" (in the settings, "Normal DB" unless changed); a replacement made with one keeps it. Changing that setting changes no replacement there is.

4. Patch to SD WZSound.
    a. Each replacement WAV is encoded to an ADPCM RWAV while patching and written at the positions recorded in the `Data` sound table (no searching of the file, no intermediate patch folder). Every identical copy of a sound (its `duplicates`) is patched too, in WZSound and in the cutscene files alike (unless the project disallows cutscenes). The file is rebuilt around the new data, so a replacement can be larger or smaller than the original.
    b. Information about the project is written after the end of the patched WZSound (see "Project information in a patched WZSound").

5. Patch to HD WZSound.
    a. The same replacements are patched into the HD WZSound using the HD positions from the same table, so HD patching only needs the HD WZSound (and HD demo files) — it does not require the SD files.

## Notes on instruction files

* An instruction key `Index_NNNN` selects every sound whose `wzprogram_index` equals `NNNN`; the range values under it filter the sound's SD audio number, `rwav_audio_number_sd` (e.g. `6 - 18`). HD shifts some of its own numbers (`rwav_audio_number_hd`); instructions always use the SD ones.
* An instruction key `DemoXX_YY_ZZZZ` selects sounds from the demo table `DemoXX_YY`; `ZZZZ` is the 0-based rank of that demo's sub-tables and the range values filter the audio number.
* The `Data` folder contains the pre-computed sound tables that drive extraction and patching: one entry per sound with its offset, size and hash in SD, HD and the size-reduced HD, plus its duplicates: the other entries with the same audio, listed by file (`{'WZSound': [ids], 'Demo05_01': [ids]}`), since about half of the cutscene sounds are copies of WZSound sounds. Each sound is kept as a WAV once: `Indexes` has WZSound's, and `Demo` only the cutscene sounds WZSound does not have. `build_sound_tables.py` writes them; the reduced-HD values come from this program's encoder, so they are rebuilt with that script whenever the encoder's output changes.

## Project information in a patched WZSound

Patching writes a small block after the end of the WZSound. The archive's header records where the archive ends and nothing in it points past that, so the block is not part of the archive; the cutscene files do not get one. It is laid out in 16-byte rows so it can be read in a hex editor (numbers are big-endian):

```
WZSPINFO  <length of the block> <layout version, 1>
TYPE      <length>   SD, HD or HDsmall (the size-reduced HD file)
VERSION   <length>   the version of this program that patched the file
NAME      <length>   the project's name
INSTRUCT  <length>   one byte for each instruction of the project
```

Each field is a row holding its name (8 bytes) and the length of its value (4 bytes), followed by the value padded to whole rows. The instruction bytes are:

| Id | Instruction | Id | Instruction |
|----|-------------|----|-------------|
| 01 | Link Sound Effects | 08 | Pipit Voice |
| 02 | Music And Jingles | 09 | Karane Voice |
| 03 | Weapon Item Sfx | 0A | Orielle Voice |
| 04 | Loftwing Sound Effects | 0B | Kina Voice |
| 05 | Zelda Voice | 0C | Kukiel Voice |
| 06 | Groose Voice | 0D | Wryna Voice |
| 07 | Fledge Voice | 0E | Beedle Voice |

`FF` stands for any other instruction: one of your own, or a standard one whose sounds were changed. The ids are listed in `project_info.py`; an id is never changed or used again, and a new standard instruction gets the next free one.

"Convert Modified WZSound to Project" reads the block: the project takes the name, the standard instructions are included again, and the changed sounds none of them selects go into one new instruction (all of the changed sounds when the block lists only `FF`).
