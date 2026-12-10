# WZSound Patcher Instruction Generator

This program makes it easy to replace sounds in Skyward Sword's `WZSound.brsar` and its cutscene files, for both the Wii version (SD) and the Switch version (HD). It is intended to be useful for SSRando.

You work in a project: you pick the sounds you want to change, give them replacements, and patch them into the game file.

## How to use it

1. **Create a project.** Start a new one, or use "Convert Modified WZSound to Project" to turn an already modified WZSound into a project. Projects you made before can be loaded again.

2. **Pick instruction files.** An instruction file lists a set of sounds, such as "Zelda Voice". Move the ones you want into your project and their sounds are listed. Standard ones are included, and you can create, edit and share your own.

3. **Replace sounds.** Select a sound and click "Replace" to open the project's Sound Bank.
    * Add your own sound files to the Sound Bank and listen to them next to the original.
    * "Edit Clips" opens the editor, where you can join several clips, trim them, add silence and fades, and apply Muffle and Echo.
    * The replacement can be made as loud as the original, on average or at its peak.
    * "Use Clips" saves the replacement. Opening it again later brings back the clips and settings it was made with.

4. **Patch.** "Patch SD WZSound" and "Patch HD WZSound" write your replacements into the game file. Each one only needs the files of its own version, and a replacement can be longer or shorter than the original.

Hover over any button or control in the program to read what it does.

## Good to know

* The WZSound and cutscene files you upload have to be unmodified. They are checked when you upload them.
* A sound that is used in several places only has to be replaced once: patching replaces every copy, in WZSound and in the cutscene files.
* A WZSound patched by this program remembers its project's name and instruction files, so converting it gives that project back.
* Replacements are WAV files in the project's `ModifiedWavs` folder. Your original sound files are never changed.

## Instruction files

Instruction files are YAML files in the `Instructions` folder. The easiest way to make one is "Create Instructions" in the program, where you listen to the sounds and tick the ones you want. Written by hand, one looks like this:

```yaml
Index_0043:
  - 1 - 13
```

`Index_0043` is the index the sounds are in and `1 - 13` is the range of sounds in it (that one is Beedle's voice). Cutscene sounds use a key like `Demo05_01_0000` instead. The numbers are always the SD ones, also when you patch HD.
