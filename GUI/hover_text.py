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
                        past.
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
                        position in the index, along with its name if it has one.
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

        "panel_replace": """
                <div style='font-size:14pt;'>File Explorer<br></div>
                <div>
                        Opens the File Explorer so you can pick the sound file you want to replace the original with. The
                        sound effect can be any size, and many types of audio files are accepted. You can still replace a
                        sound effect you have already replaced, and this will give you the option to crop the sound effect
                        to your liking.
                </div>
        """,

        "panel_test": """
                <div style='font-size:14pt;'>Sound Bank<br></div>
                <div>
                        Opens the Sound Bank for the selected sound effect. The Sound Bank is a list of sound effects you
                        added to this project, so you can listen to them before choosing one as the replacement. This
                        saves you from looking for a file every time, and from replacing a sound effect without having
                        heard it first. You can also join several sound effects of the Sound Bank into one replacement.
                </div>
        """,

        # ----- Sound Bank (shown after clicking "Sound Bank") -----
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
                        the dropdown to put them in it.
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
                        one you want, click Replace to use it as the replacement, or click Add Clip to join it with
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
                        away. You can add as many clips as you like; each one shows its clip number on the right. When
                        you click Replace, the clips are joined into one sound effect.<br><br>
                        If the sound effect you selected is already a clip, this button says "Remove Clip" and takes it
                        out again.
                </div>
        """,

        "panel_replace_sound_bank": """
                <div style='font-size:14pt;'>Replace<br></div>
                <div>
                        Replaces the original sound effect with the one you selected in the Sound Bank. This will give you
                        the option to crop the sound effect to your liking, and then shows the sound effects of your project
                        again.<br><br>
                        If you added clips, Replace uses the clips instead of the selected sound effect. It opens a window
                        where you can put the clips in order and crop each one before they are joined.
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
                        is then a purple bar on top which you can shorten by dragging either of its ends, and then move
                        across the gray bar by dragging its middle, to select the portion of the audio you want to use.
                        When a Silence is selected in the List of Clips, the purple bar is how long that silence is: drag
                        its end to make it longer or shorter, up to five seconds.
                </div>
        """,

        "trim_fade_checkbox": """
                <div style='font-size:14pt;'>Fade Clips<br></div>
                <div>
                        Makes the clips fade into each other instead of one stopping and the next one starting: the end
                        of each clip overlaps the start of the next, the first getting quieter while the second gets
                        louder. While it is ticked, a slider next to it sets how long they overlap. A Silence in the list
                        fades like a clip, so the clip before it fades out and the clip after it fades in. Play to hear
                        the result before you use it. Your sound files are not changed.
                </div>
        """,

        "trim_fade_slider": """
                <div style='font-size:14pt;'>Fade Length<br></div>
                <div>
                        How long each clip overlaps the next one, up to half a second. The replacement gets shorter by
                        this much for every clip after the first. Two clips never overlap by more than half of the
                        shorter one, so a short clip fades less than the slider says.
                </div>
        """,

        "trim_play_pause": """
                <div style='font-size:14pt;'>Play/Pause<br></div>
                <div>
                        Will play or pause the selected sound effect.
                </div>
        """,

        "trim_seek_slider": """
                <div style='font-size:14pt;'>Seek Slider<br></div>
                <div>
                        Allows you to move to where in the sound effect you want to listen, along with telling you how long
                        the sound effect is.
                </div>
        """,

        "trim_cancel_button": """
                <div style='font-size:14pt;'>Cancel<br></div>
                <div>
                        Will cancel replacing the sound effect.
                </div>
        """,

        "trim_use_button": """
                <div style='font-size:14pt;'>Use Selection<br></div>
                <div>
                        Will use the selected portion of the sound effect.
                </div>
        """,

        "trim_muffle_checkbox": """
                <div style='font-size:14pt;'>Muffle<br></div>
                <div>
                        Makes the sound effect sound as if it is heard under water, by removing everything but its low
                        tones. The volume is then turned up so it stays about as loud as it was. While it is ticked, a
                        slider next to it sets how muffled the sound is. Play to hear the result before you use it. If
                        there are several clips, it applies to all of them. Your sound files are not changed: only the
                        replacement is muffled.
                </div>
        """,

        "trim_muffle_slider": """
                <div style='font-size:14pt;'>Muffle Amount<br></div>
                <div>
                        How muffled the sound effect is. At 100% only its low tones are left, as if it is heard under
                        water. The lower you set it, the more of the high tones are kept, until at 1% the sound is
                        nearly as it was.
                </div>
        """,

        "trim_echo_checkbox": """
                <div style='font-size:14pt;'>Echo<br></div>
                <div>
                        Adds an echo: the sound effect is heard again a quarter of a second later, quieter each time.
                        The echo goes on after the sound effect has ended, so the replacement becomes longer. While it
                        is ticked, a slider next to it sets how strong the echo is. Play to hear the result before you
                        use it. If there are several clips, the echo is added to all of them joined together. Your
                        sound files are not changed: only the replacement gets the echo.
                </div>
        """,

        "trim_echo_slider": """
                <div style='font-size:14pt;'>Echo Amount<br></div>
                <div>
                        How strong the echo is. The higher you set it, the louder the echo is and the longer it goes
                        on: from a single quiet repeat, a quarter of a second long, up to seven repeats that take a
                        second and three quarters at 100%.
                </div>
        """,

        # ----- Trimming a replacement when clips were added in the Sound Bank -----
        "clips_list": """
                <div style='font-size:14pt;'>List of Clips<br></div>
                <div>
                        The clips you added in the Sound Bank, in the order they will play, joined into one sound effect.
                        Click a clip to crop it with the Trim Bar under the list. Drag a clip up or down to change the
                        order. A Silence you added is listed here too: click it to change how long it is.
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

        "clips_remove": """
                <div style='font-size:14pt;'>Remove Clip<br></div>
                <div>
                        Takes the selected clip out of the list. The sound effect itself stays in the Sound Bank.
                </div>
        """,

        "clips_play_pause": """
                <div style='font-size:14pt;'>Play/Pause<br></div>
                <div>
                        Will play or pause all of the clips, one after another in the order of the list, each one cropped
                        the way you set it.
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
                <div style='font-size:14pt;'>Add More Clips<br></div>
                <div>
                        Goes back to the Sound Bank so you can add more clips. The clips you have are kept, along with
                        their order and how you cropped them.
                </div>
        """,

        "clips_cancel_button": """
                <div style='font-size:14pt;'>Cancel<br></div>
                <div>
                        Will cancel replacing the sound effect and goes back to the Sound Bank. The clips you added are
                        not kept.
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
