def get_hover_descriptions() -> dict[str, str]:
	return {
        # ----- Top of the main window -----
        "button_create_project": """
                <div style='font-size:14pt;'>Create Project<br></div>
                <div>
                        A Project is the sound effects you want to edit along with the edits you have made. Hitting this
                        button will create a new project. You can have multiple projects at the same time that you can come
                        back to. When creating a project you will be asked for a name. The name should describe what it is
                        for or does.
                </div>
        """,

        "button_load_project": """
                <div style='font-size:14pt;'>Load Project<br></div>
                <div>
                        Once you have a project, you can load it here. You can pick any project you have worked on in the
                        past. The project you opened last is at the top of the list and selected to begin with.
                </div>
        """,

        "button_convert_project": """
                <div style='font-size:14pt;'>Convert Modified WZSound to Project<br></div>
                <div>
                        This button converts a WZSound that was already edited into the project format used here. For
                        example, if you made a custom WZSound in the past, or made a custom WZSound but deleted your
                        project, you can load that WZSound here and it will find all the sound effects you changed and build
                        a new project with them. Just like when creating a project, make sure you name it something that
                        tells you what it is for. In addition, you will be asked to name the instruction file.<br>
                </div>
                <div>
                        Instruction files are used to track what sound effects your project should be editing. So when you
                        convert your WZSound to a project, it will make an instruction file of the changes it had.
                </div>
        """,

        "button_settings": """
                <div style='font-size:14pt;'>Settings &#9967;<br></div>
                <div>
                        The settings allow you to change various ways this program behaves, including hiding these tooltips
                        if you don't need them.
                </div>
        """,

        # ----- "Settings" window -----
        "settings_hide_descriptions": """
                <div style='font-size:14pt;'>Hide Descriptions<br></div>
                <div>
                        If enabled, these tooltips will not be shown anymore.
                </div>
        """,

        "settings_reduce_hd": """
                <div style='font-size:14pt;'>Reduce HD Output</div>
                <div>
                        If enabled, the program will create a version of the HD WZSound that uses ADPCM compression instead
                        of PCM. This will reduce the file size by about 75%. When you enable this option it will have to
                        spend a long time making the file. However, it will only have to do this once.
                </div>
        """,

        "settings_auto_play": """
                <div style='font-size:14pt;'>Auto Play on Click<br></div>
                <div>
                        If enabled, when you click on a sound effect it will immediately play it. Paired with using the up
                        and down arrow keys, it can be an easy way to play a long list of sounds.
                </div>
        """,

        "settings_start_on_modified": """
                <div style='font-size:14pt;'>Start on Modified<br></div>
                <div>
                        If enabled, when you click on a sound effect it will start on the modified version if available.
                </div>
        """,

        "settings_start_expanded": """
                <div style='font-size:14pt;'>Start Expanded<br></div>
                <div>
                        If enabled, all dropdowns will start fully expanded where relevant.
                </div>
        """,

        "settings_default_level": """
                <div style='font-size:14pt;'>Default DB<br></div>
                <div>
                        Chooses which volume option a replacement starts on where you edit its clips: Normal DB, Match
                        AVG DB or Match Peak DB. Those three are described where you pick them, between the Original
                        Sound and the Replacement Sound. A replacement that you made with a volume option keeps the
                        one it was made with.<br><br>
                        Changing this also changes the replacements of the open project that never had a volume option
                        picked for them: the ones made before there were volume options, and the ones that did not
                        come from the Sound Bank. They are made again right away, as loud as the new option says, each
                        from the way it was made. Pick Normal DB to get them back exactly as they were made.<br><br>
                        Replacements that have their own volume option are not changed, and neither are other
                        projects.
                </div>
        """,

        "settings_close_button": """
        """,

        # ----- Instruction lists page -----
        "button_create_instructions": """
                <div style='font-size:14pt;'>Create Instructions<br></div>
                <div>
                        Instructions are all the sound effects you want this program to modify. That may be Link's Sound
                        Effects, Music or other types. This program is packaged with Instructions you are likely to want.
                        However, if there are instructions that aren't provided by this program, then you can explore sound
                        effects and pick the ones you want to package together. You will be asked for a name for your
                        instructions. The name should describe what kind of sound effects it will contain.
                </div>
        """,

        "button_edit_instructions": """
                <div style='font-size:14pt;'>Edit Instructions<br></div>
                <div>
                        Allows you to edit existing Instruction files. You can edit Instructions you made or Instructions
                        bundled with this program. Keep in mind that if you edit an Instruction file bundled with this
                        program, your changes will be overwritten if this program is updated. However, your changes will be
                        backed up to a Backup folder inside the Instructions folder.
                </div>
        """,

        "button_explore_sounds": """
                <div style='font-size:14pt;'>Explore Sounds<br></div>
                <div>
                        Allows you to play every UNIQUE sound effect in the WZSound file. This program will only show unique
                        sound effects and will only let unique sound effects be added as instructions. When you patch the
                        WZSound with your changes, any change you made to a sound effect with copies will also be applied to
                        those copies. This saves you from having to change the same sound effect multiple times.
                </div>
        """,

        "button_extract_instructions": """
                <div style='font-size:14pt;'>Extract Instructions<br></div>
                <div>
                        Extracts the original sound effects of every Instruction file as WAV files. Each Instruction gets
                        its own folder inside "Instructions/Sounds", named after the Instruction. This lets you listen to
                        or edit the sound effects of an Instruction outside of this program. The WAV files have the same
                        names they have in a project. Extracting again updates the folders: sound effects an Instruction
                        no longer includes are removed from its folder. You need to upload a WZSound first.
                </div>
        """,

        # ----- Window shown after "Extract Instructions" finishes -----
        "extract_instructions_done_open_button": """
                <div style='font-size:14pt;'>Open Sounds Location<br></div>
                <div>
                        Opens the "Instructions/Sounds" folder, which has one folder of WAV files for each Instruction.
                </div>
        """,

        "extract_instructions_done_close_button": """
        """,

        # ----- "Edit Instructions" window (pick which instructions to edit) -----
        "picker_instruction_list": """
                <div style='font-size:14pt;'>List of Instructions<br></div>
                <div>
                        Pick an Instruction file you wish to edit.
                </div>
        """,

        "picker_edit_button": """
                <div style='font-size:14pt;'>Edit<br></div>
                <div>
                        Chooses the selected file to edit.
                </div>
        """,

        "picker_cancel_button": """
        """,

        "list_options": """
                <div style='font-size:14pt;'>All Options<br></div>
                <div>
                        Once you load a project, this will show all Instruction files currently available. Any Instructions
                        in this section will not be added to your project. However, you can choose to add any of these
                        Instructions to your project. Every Instruction you add to your project will allow you to edit the
                        sound effects defined by those Instructions.
                </div>
        """,

        "button_move": """
                <div style='font-size:14pt;'>Move<br></div>
                <div>
                        Will move any Instructions currently selected to the other side. So either from All Options to Your
                        Project, or from Your Project back to All Options.
                </div>
        """,

        "list_project": """
                <div style='font-size:14pt;'>Your Project<br></div>
                <div>
                        Your Project defines what sound effects you wish to edit. You will pick a set of Instructions which
                        will define what sound effects you want. You can have multiple sets of Instructions enabled at once.
                </div>
        """,

        # ----- Sound list page (creating or editing instructions, exploring sounds) -----
        "button_save_changes": """
                <div style='font-size:14pt;'>Save Changes</div>
                <div>
                        Will save all changes you made to the Instruction file.
                </div>
        """,

        "button_cancel_changes": """
                <div style='font-size:14pt;'>Cancel Changes</div>
                <div>
                        Will discard all changes you made to the Instruction file.
                </div>
        """,

        "button_back": """
                <div style='font-size:14pt;'>Back<br></div>
                <div>
                        Takes you back to the previous page.
                </div>
        """,

        "browser_radio_indexes": """
                <div style='font-size:14pt;'>Indexes<br></div>
                <div>
                        Displays all sound effects from the WZSound file.
                </div>
        """,

        "browser_radio_cutscenes": """
                <div style='font-size:14pt;'>Cutscenes</div>
                <div>
                        Displays all sound effects from the Cutscene files.
                </div>
        """,

        "browser_group_header": """
                <div style='font-size:14pt;'>Index<br></div>
                <div>
                        An index is a collection of sound effects found in .brsar files. You can see how many sound effects
                        each Index has and even how many you have in your Instructions if you are Creating or Editing
                        Instructions. You can click on it to see each sound effect and play them. Some indexes could be
                        missing if every sound effect they have is a duplicate of one in a different index.
                </div>
        """,

        "browser_group_checkbox": """
                <div style='font-size:14pt;'>Instruction Checkbox<br></div>
                <div>
                        If you check this, then all of its sound effects will be added as instructions. If you only want
                        some of them, then open the dropdown and click on only the ones you want.
                </div>
        """,

        "browser_sound_row": """
                <div style='font-size:14pt;'>Sound Effect<br></div>
                <div>
                        One of the sound effects from this index. There are sound effects across many indexes. Only unique
                        sound effects are listed. This means that the real index might have more sound effects, but they are
                        duplicates which already show up in a different index.
                </div>
        """,

        "browser_sound_checkbox": """
                <div style='font-size:14pt;'>Sound Effect Checkbox<br></div>
                <div>
                        When checked, this sound effect will be added to your instructions.
                </div>
        """,

        "browser_play_pause": """
                <div style='font-size:14pt;'>Play/Pause<br></div>
                <div>
                        Will play or pause the selected sound effect.
                </div>
        """,

        "browser_seek_slider": """
                <div style='font-size:14pt;'>Seek Slider<br></div>
                <div>
                        Allows you to move to where in the sound effect you want to listen, along with telling you how long
                        the sound effect is.
                </div>
        """,

        # ----- Uploads and cutscene setting -----
        "button_upload_sd_cutscene": """
                <div style='font-size:14pt;'>Upload SD WZSound<br></div>
                <div>
                        A requirement if you want to patch to the Wii version of the game. ALL projects can be patched to
                        both SD and HD regardless of whether you had that WZSound when you made them. You just cannot patch
                        without the unmodified WZSound.<br>
                </div>
                <div>
                        Make sure the WZSound you give is an unmodified Wii version WZSound.
                </div>
        """,

        "button_upload_sd_cutscene_folder": """
                <div style='font-size:14pt;'>Upload SD Cutscene Folder<br></div>
                <div>
                        A requirement if you want to edit cutscene sound effects for the Wii version of the game.
                </div>
        """,

        "button_upload_hd_cutscene": """
                <div style='font-size:14pt;'>Upload HD WZSound</div>
                <div>
                        A requirement if you want to patch to the Switch version of the game. ALL projects can be patched to
                        both SD and HD regardless of whether you had that WZSound when you made them. You just cannot patch
                        without the unmodified WZSound.<br>
                </div>
                <div>
                        Make sure the WZSound you give is an unmodified Switch version WZSound.
                </div>
        """,

        "button_upload_hd_cutscene_folder": """
                <div style='font-size:14pt;'>Upload HD Cutscene Folder<br></div>
                <div>
                        A requirement if you want to edit cutscene sound effects for the Switch version of the game.
                </div>
        """,

        "combo_allow_cutscene": """
                <div style='font-size:14pt;'>Allow Cutscene<br></div>
                <div>
                        This determines whether sound effects from the cutscenes are added to your project. If you allow
                        cutscenes, then the sound effects from cutscenes defined by your instructions will be included in
                        the list below.
                </div>
        """,

        # ----- Project sounds -----
        "sound_group_header": """
                <div style='font-size:14pt;'>Instruction Header<br></div>
                <div>
                        This is a dropdown list of every sound effect defined by that Instruction file. Clicking on it will
                        show the sound effects. It also tells you how many sound effects you have modified out of how many
                        total sound effects it has. In the event that different sets of Instructions request the same sound
                        effect, that sound effect will appear in the Instruction dropdown highest in the list.
                </div>
        """,

        "sound_row_button": """
                <div style='font-size:14pt;'>Sound Effect<br></div>
                <div>
                        This is one of the sound effects you can modify. These are requested by the Instructions you
                        included in this project. The Red/Green dot on the left tells you whether it has been modified yet.
                        Red means not modified and Green means modified. Each one is named with its Index number and
                        position in the index, along with its name if it has one. Keep the mouse still over one to see
                        which sound effects of the Sound Bank it was replaced with.
                </div>
        """,

        # ----- Player panel (under the sound list while a project is loaded) -----
        "radio_original": """
                <div style='font-size:14pt;'>Original<br></div>
                <div>
                        Allows for sound controls of the original sound effect this entry had.
                </div>
        """,

        "radio_modified": """
                <div style='font-size:14pt;'>Modified<br></div>
                <div>
                        Allows for sound controls of the modified sound effect you gave this.
                </div>
        """,

        "panel_test": """
                <div style='font-size:14pt;'>Replace<br></div>
                <div>
                        Opens the Sound Bank for the selected sound effect, to replace it. The Sound Bank is a list of sound effects you
                        added to this project, so you can listen to them before choosing one as the replacement. This
                        saves you from looking for a file every time, and from replacing a sound effect without having
                        heard it first. You can also join several sound effects of the Sound Bank into one replacement.
                        <br><br>
                        If you already replaced this sound effect using the Sound Bank, the clips it was made from are
                        added again, cropped the way you had them and with the effects you used. Click Edit Clips there to
                        change them.
                </div>
        """,

        # ----- Sound Bank (shown after clicking "Replace") -----
        "panel_test_back": """
                <div style='font-size:14pt;'>Back<br></div>
                <div>
                        Leaves the Sound Bank without replacing anything and shows the sound effects of your project again.
                        Clips you added are not kept.
                </div>
        """,

        "sound_bank_add": """
                <div style='font-size:14pt;'>Add Sound Effects to Sound Bank<br></div>
                <div>
                        Lets you pick any number of sound files to add to the Sound Bank of this project. They are copied
                        into the "SoundBank" folder inside your project folder, and every sound effect in that folder is
                        listed here by its file name. Sound effects added with this button are listed below the
                        dropdowns. Many types of audio files are accepted.
                </div>
        """,

        "sound_bank_add_group": """
                <div style='font-size:14pt;'>Add Dropdown<br></div>
                <div>
                        Adds a dropdown to the Sound Bank so you can keep sound effects together, for example one dropdown
                        for each character. You will be asked for its name. To put sound effects in a dropdown, drag
                        them onto it. A dropdown is a folder with that name inside the "SoundBank" folder of your project.
                </div>
        """,

        "sound_bank_group_header": """
                <div style='font-size:14pt;'>Sound Bank Dropdown<br></div>
                <div>
                        A dropdown you added to the Sound Bank. Clicking on it will show or hide the sound effects in it.
                        The number tells you how many sound effects it has. Drag sound effects of the Sound Bank onto
                        the dropdown to put them in it. When sound effects in it are added as clips, it says on the
                        right how many of them, so you can tell even while the dropdown is closed.
                </div>
        """,

        "sound_bank_group_delete": """
                <div style='font-size:14pt;'>Delete<br></div>
                <div>
                        Deletes this dropdown. The sound effects in it are not deleted: they are moved out of the dropdown
                        and listed below the dropdowns.
                </div>
        """,

        "sound_bank_row_button": """
                <div style='font-size:14pt;'>Sound Bank Sound Effect<br></div>
                <div>
                        One of the sound effects in the Sound Bank of this project. Click it to listen to it. If it is the
                        one you want, click Edit Clips to make the replacement from it, or click Add Clip to join it with
                        other sound effects.<br><br>
                        "Used" on the right tells you how many sound effects of your project are currently replaced with
                        this one. It goes down again when one of them is replaced with something else.<br><br>
                        You can drag it onto a dropdown to put it in that dropdown, or drag it below the dropdowns to
                        take it out of one. To move several at once, hold Ctrl and click each one, or hold Shift and
                        click to mark everything from the last one you clicked, then drag any of the marked ones.
                </div>
        """,

        "radio_original_sound_bank": """
                <div style='font-size:14pt;'>Original<br></div>
                <div>
                        Allows for sound controls of the original sound effect you are replacing, so you can compare it
                        with the sound effects in the Sound Bank.
                </div>
        """,

        "radio_modified_sound_bank": """
                <div style='font-size:14pt;'>Modified<br></div>
                <div>
                        Allows for sound controls of the sound effect you selected in the Sound Bank.
                </div>
        """,

        "panel_add_clip": """
                <div style='font-size:14pt;'>Add Clip / Remove Clip<br></div>
                <div>
                        Adds the sound effect you selected in the Sound Bank as a clip, instead of replacing with it right
                        away. You can add as many clips as you like; each one shows its clip number on the right. Click
                        Edit Clips to go on to the clips, where they are joined into one sound effect.<br><br>
                        If the sound effect you selected is already a clip, this button says "Remove Clip" and takes it
                        out again.
                </div>
        """,

        "panel_replace_sound_bank": """
                <div style='font-size:14pt;'>Edit Clips<br></div>
                <div>
                        Goes on to the clips you added, to make the replacement of the original sound effect from them.
                        The sound effect you selected in the Sound Bank is added as a clip first, if it is not one yet,
                        so you do not have to click Add Clip for a single sound effect.<br><br>
                        The list of sound effects then makes room for the List of Clips, where you can put the clips in
                        order, crop each one, add silence and effects, and listen to the result. Nothing is replaced
                        until you click Use Clips there.
                </div>
        """,

        "btn_play_pause": """
                <div style='font-size:14pt;'>Play/Pause<br></div>
                <div>
                        Will play or pause the selected sound effect.
                </div>
        """,

        "seek_slider": """
                <div style='font-size:14pt;'>Seek Slider<br></div>
                <div>
                        Allows you to move to where in the sound effect you want to listen, along with telling you how long
                        the sound effect is.
                </div>
        """,

        # ----- Trimming a replacement (shown in place of the list of sounds after picking one) -----
        "trim_bar": """
                <div style='font-size:14pt;'>Trim Bar<br></div>
                <div>
                        This UI element shows two things. There is a gray bar which is the base uploaded audio file. There
                        is then a colored bar on top which you can shorten by dragging either of its ends, and then move
                        across the gray bar by dragging its middle, to select the portion of the audio you want to use.
                        The color is the one the clip has in the Seek Slider: purple for the first clip, yellow for the
                        second, purple again for the third, and so on.<br><br>
                        When a Silence is selected in the List of Clips, the bar is gray and shows how long that silence
                        is: drag its end to make it longer or shorter, up to five seconds.
                </div>
        """,

        "trim_fade_bar": """
                <div style='font-size:14pt;'>Fade Bar<br></div>
                <div>
                        Shows the Fade that is selected in the List of Clips, and lets you set it. The bar is the clip
                        before the Fade followed by the clip after it, each in its own color and as long as it is. The
                        white line is where the two clips meet.<br><br>
                        Between the two grips the clips fade into each other: the first clip gets quieter while the
                        second gets louder, both at the same time, which the slope from one grip to the other shows.
                        Drag the grip on the left to set where the fade begins and the grip on the right to set where
                        it ends. Each can be dragged all the way to the end of its clip, but not past the line.<br><br>
                        For as long as the fade is, the two clips are heard together: the second clip starts that
                        long before the first one ends, so the sound gets shorter by the length of the fade.<br><br>
                        The fade can be longer than the shorter of the two clips. That clip is then heard only while
                        the other one plays, fading from its start to its end, and the longer clip fades for as long
                        as the fade is, up to all of it. The sound then does not get any shorter than the longer
                        clip.<br><br>
                        A Fade In, at the top of the list, shows only the clip after it: it gets louder up to the grip.
                        A Fade Out, at the bottom of the list, shows only the clip before it: it gets quieter from the
                        grip on. Those two do not change how long the sound is.
                </div>
        """,

        "trim_seek_slider": """
                <div style='font-size:14pt;'>Seek Slider<br></div>
                <div>
                        Allows you to move to where in the Replacement Sound you want to listen, along with telling you how
                        long the Replacement Sound is. Its colours show which clip you hear when: the first clip is purple, the
                        second yellow, the third purple again, and so on. Where a clip fades its colour fades too, so
                        where two clips fade into each other you see one colour turn into the other. A Silence or the
                        end of an Echo has no colour.
                </div>
        """,

        "trim_original_play_pause": """
                <div style='font-size:14pt;'>Play/Pause Original<br></div>
                <div>
                        Will play or pause the Original Sound: the sound effect you are replacing, the way the game has
                        it. Use it to compare the original with your Replacement Sound below. Only one of the two plays
                        at a time, so playing one pauses the other.
                </div>
        """,

        "trim_original_seek_slider": """
                <div style='font-size:14pt;'>Original Seek Slider<br></div>
                <div>
                        Allows you to move to where in the Original Sound you want to listen, along with telling you how
                        long the original sound effect is. It has no colours: those belong to the clips of your
                        Replacement Sound.
                </div>
        """,

        "trim_level_normal": """
                <div style='font-size:14pt;'>Normal DB<br></div>
                <div>
                        Leaves the volume of the Replacement Sound the way your clips and effects made it. Nothing is
                        compared with the Original Sound.
                </div>
        """,

        "trim_level_average": """
                <div style='font-size:14pt;'>Match AVG DB<br></div>
                <div>
                        Makes the Replacement Sound as loud as the Original Sound on average. The average volume (in dB)
                        of the whole Original Sound is compared with the average volume of the whole Replacement Sound.
                        The Replacement Sound is then turned up until the two match, or turned down if it was the louder
                        one. This is done last, after the clips are joined and the effects are applied, and Play lets
                        you hear the result.<br><br>
                        If its loudest points reach the maximum before the averages match, it is turned up further
                        anyway and those loud points are held just under the maximum, so they do not distort. The
                        volume dips for a moment around each of them, which makes the Replacement Sound more even: its
                        quiet parts come up more than its loud parts. A sound effect that would need far too much of
                        that stays a little quieter than the Original Sound.<br><br>
                        Quiet parts count toward the average too: a Silence, a Fade or the end of an Echo makes the
                        average lower, so the rest is turned up more.<br><br>
                        This can not be picked when the Original Sound is not available.
                </div>
        """,

        "trim_level_peak": """
                <div style='font-size:14pt;'>Match Peak DB<br></div>
                <div>
                        Makes the loudest point of the Replacement Sound as loud as the loudest point of the Original
                        Sound. Only those two peaks (in dB) are compared. The Replacement Sound is then turned up until
                        its peak matches, or turned down if its peak was the higher one. This is done last, after the
                        clips are joined and the effects are applied, and Play lets you hear the result.<br><br>
                        Two sound effects with the same peak can still sound differently loud, for example when one of
                        them has a single short spike. Match AVG DB compares how loud they are overall.<br><br>
                        This can not be picked when the Original Sound is not available.
                </div>
        """,

        "trim_muffle_slider": """
                <div style='font-size:14pt;'>Muffle<br></div>
                <div>
                        Makes the sound effect sound as if it is heard under water, by removing its high tones. The
                        slider sets how muffled it is: at 0% it is not muffled, and the higher you set it the fewer of
                        the high tones are kept, until at 100% only the low tones are left. The volume is then turned up
                        so it stays about as loud as it was.<br><br>
                        Play to hear the result before you use it. If there are several clips, it applies to all of
                        them. Your sound files are not changed: only the replacement is muffled.
                </div>
        """,

        "trim_echo_slider": """
                <div style='font-size:14pt;'>Echo<br></div>
                <div>
                        Adds an echo: the sound effect is heard again a quarter of a second later, quieter each time.
                        The echo goes on after the sound effect has ended, so the replacement becomes longer. The
                        slider sets how strong the echo is: at 0% there is none, and the higher you set it the louder
                        the echo is and the longer it goes on, from a single quiet repeat up to seven repeats that take
                        a second and three quarters at 100%.<br><br>
                        Play to hear the result before you use it. If there are several clips, the echo is added to all
                        of them joined together. Your sound files are not changed: only the replacement gets the echo.
                </div>
        """,

        # ----- Trimming a replacement: the clips it is made of -----
        "clips_list": """
                <div style='font-size:14pt;'>List of Clips<br></div>
                <div>
                        The clips you added in the Sound Bank, in the order they will play, joined into one sound effect.
                        Click a clip to crop it with the Trim Bar under the list. Drag a clip up or down to change the
                        order. A Silence or a Fade you added is listed here too: click it to change how long it is.
                </div>
        """,

        "clips_move_up": """
                <div style='font-size:14pt;'>Move Up<br></div>
                <div>
                        Moves the selected clip one place up, so it plays earlier.
                </div>
        """,

        "clips_move_down": """
                <div style='font-size:14pt;'>Move Down<br></div>
                <div>
                        Moves the selected clip one place down, so it plays later.
                </div>
        """,

        "clips_add_silence": """
                <div style='font-size:14pt;'>Add Silence<br></div>
                <div>
                        Adds half a second of silence to the list, right after the selected clip. Use it to leave a pause
                        between two clips, or before the first or after the last one. Click the Silence in the list and
                        drag the end of the Trim Bar to change how long it is. You can move and remove it like a clip.
                </div>
        """,

        "clips_add_fade": """
                <div style='font-size:14pt;'>Add Fade<br></div>
                <div>
                        Adds a Fade to the list, right after the selected clip. A Fade is not a sound: it tells the
                        clips next to it how to fade, and the list names it by what it does where it is.<br><br>
                        <b>Fade Between</b> two clips: the clip before it gets quieter while the clip after it gets
                        louder, both at the same time. For that long the two are heard together, so the sound gets
                        shorter by the length of the fade (but never shorter than the longer of the two clips).<br>
                        <b>Fade In</b>, at the top of the list: the first clip starts silent and gets louder.<br>
                        <b>Fade Out</b>, at the bottom of the list: the last clip gets quieter until it is silent.<br><br>
                        Move it with Move Up and Move Down or by dragging it. Click the Fade in the list to see it in
                        the Fade Bar, and drag the grips there to change where it begins and ends. Without a Fade
                        between them, one clip simply follows the other.
                </div>
        """,

        "clips_remove": """
                <div style='font-size:14pt;'>Remove Clip<br></div>
                <div>
                        Takes the selected clip out of the list. The sound effect itself stays in the Sound Bank.
                </div>
        """,

        "clips_play_pause": """
                <div style='font-size:14pt;'>Play/Pause<br></div>
                <div>
                        Will play or pause the Replacement Sound: all of the clips, one after another in the order of the
                        list, each one cropped the way you set it, with the effects and the volume option applied.
                        Playing it pauses the Original Sound above.
                </div>
        """,

        "clips_use_button": """
                <div style='font-size:14pt;'>Use Clips<br></div>
                <div>
                        Joins the clips into one sound effect, in the order of the list and cropped the way you set them,
                        and uses it as the replacement.
                </div>
        """,

        "clips_add_more_button": """
                <div style='font-size:14pt;'>Add Clips<br></div>
                <div>
                        Goes back to the Sound Bank so you can add more clips. The clips you have are kept, along with
                        their order and how you cropped them.
                </div>
        """,

        "clips_back_button": """
                <div style='font-size:14pt;'>Back<br></div>
                <div>
                        Goes back to the Sound Bank without replacing the sound effect yet. The clips you have are kept,
                        along with their order, how you cropped them and the effects, the same as Add Clips. The Escape
                        key does this too.
                </div>
        """,

        # ----- Patching -----
        "patch_sd": """
                <div style='font-size:14pt;'>Patch SD WZSound<br></div>
                <div>
                        This patches a new WZSound file with all the changes you made in your project. This can only be done
                        if you have uploaded an unmodified WZSound from the Wii. This will also patch the Cutscene files if
                        enabled.
                </div>
        """,

        "load_sd": """
                <div style='font-size:14pt;'>Load SD WZSound Folder<br></div>
                <div>
                        Opens the folder containing your modified SD WZSound file patched according to your project.
                </div>
        """,

        "patch_hd": """
                <div style='font-size:14pt;'>Patch HD WZSound<br></div>
                <div>
                        This patches a new WZSound file with all the changes you made in your project. This can only be done
                        if you have uploaded an unmodified WZSound from the Switch. This will also patch the Cutscene files
                        if enabled.
                </div>
        """,

        "load_hd": """
                <div style='font-size:14pt;'>Load HD WZSound Folder<br></div>
                <div>
                        Opens the folder containing your modified HD WZSound file patched according to your project.
                </div>
        """,

        # ----- "Convert Modified" window -----
        "convert_project_name_input": """
                <div style='font-size:14pt;'>Project Name<br></div>
                <div>
                        The name you want your project to be. It should describe what this project is about.
                </div>
        """,

        "convert_instruction_name_input": """
                <div style='font-size:14pt;'>Instruction File Name<br></div>
                <div>
                        The name of the auto-generated instruction file for your project.
                </div>
        """,

        "convert_submit_button": """
                <div style='font-size:14pt;'>Submit WZSound<br></div>
                <div>
                        Will create a project using a WZSound file that was already edited in the past.
                </div>
        """,

        "convert_submit_demo_button": """
                <div style='font-size:14pt;'>Submit Demo Folder<br></div>
                <div>
                        Will create a project adding in the Demo Folder into the project.
                </div>
        """,

        "convert_continue_button": """
        """,

        # ----- Window shown after a project's sounds are set up -----
        "success_close_button": """
        """,

        # ----- Windows shown after patching -----
        "patch_sd_done_open_button": """
                <div style='font-size:14pt;'>Should not be able to see this</div>
        """,

        "patch_sd_done_close_button": """
        """,

        "patch_hd_done_open_button": """
                <div style='font-size:14pt;'>Should not be able to see this</div>
        """,

        "patch_hd_done_close_button": """
        """,
    }
