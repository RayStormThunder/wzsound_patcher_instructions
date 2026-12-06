def get_hover_descriptions() -> dict[str, str]:
	return {
        # ----- Top of the main window -----
        "button_create_project": """
                <div style='font-size:14pt;'>Create Project<br></div>
                <div>
                        A Project is the sound effects you want to edit along with edits you have made. Hitting this button
                        will create a new project. You can have multiple projects at the same time that you can come back
                        to. When creating a project you will be asked for a name. The name should describe what it is for or
                        does.
                </div>
        """,

        "button_load_project": """
                <div style='font-size:14pt;'>Load Project<br></div>
                <div>
                        After once you have a project, you can load the project here. You can pick any project you have
                        worked on in the past.
                </div>
        """,

        "button_convert_project": """
                <div style='font-size:14pt;'>Convert Modified WZSound to Project<br></div>
                <div>
                        This button is for the purpose of converting a WZSound that was edited already and converting into
                        the project format used here. For example, if you made a custom WZSound in the past or made a custom
                        WZSound but deleted your project. You can load those WZSound into here and it will find all the
                        sound effects you changed and build a new project with them. Just like when creating a project, make
                        sure you name it something that tells you what it is for. In addition, you will be asked to name the
                        instruction file.<br>
                </div>
                <div>
                        Instruction files are used to track what sound effects your project should be editing. So when you
                        convert your WZSound to a project it will make a instruction file of the changes it had.
                </div>
        """,

        "button_settings": """
                <div style='font-size:14pt;'>Settings &#9967;<br></div>
                <div>
                        The settings allows you to change various ways this program interacts. Including hiding these
                        tooltips if you don't need them.
                </div>
        """,

        # ----- "Settings" window -----
        "settings_hide_descriptions": """
                <div style='font-size:14pt;'>Hide Descriptions</div>
                <div>
                        The "Hide Descriptions" checkbox in the "Settings" window.
                </div>
        """,

        "settings_reduce_hd": """
                <div style='font-size:14pt;'>Reduce HD Output</div>
                <div>
                        The "Reduce HD Output" checkbox in the "Settings" window.
                </div>
        """,

        "settings_auto_play": """
                <div style='font-size:14pt;'>Auto Play on Click</div>
                <div>
                        The "Auto Play on Click" checkbox in the "Settings" window.
                </div>
        """,

        "settings_start_on_modified": """
                <div style='font-size:14pt;'>Start on Modified</div>
                <div>
                        The "Start on Modified" checkbox in the "Settings" window.
                </div>
        """,

        "settings_start_expanded": """
                <div style='font-size:14pt;'>Start Expanded</div>
                <div>
                        The "Start Expanded" checkbox in the "Settings" window.
                </div>
        """,

        "settings_close_button": """
                <div style='font-size:14pt;'>Close</div>
                <div>
                        The "Close" button in the "Settings" window.
                </div>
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
                        program, it will overwrite the changes if this program is updated. However your changes will be
                        backed up to a Backup folder inside the Instructions folder.
                </div>
        """,

        "button_explore_sounds": """
                <div style='font-size:14pt;'>Explore Sounds<br></div>
                <div>
                        Allows you to play every UNIQUE sound effect in the WZSound file. This program only will show unique
                        sound effects and will only let unique sound effects be added as instructions. When you patch the
                        WZSound with your changes, any change you made to a sound effect with copies will also be applied to
                        those copies. This prevents you from having to change multiple of the same sound effect.
                </div>
        """,

        # ----- "Edit Instructions" window (pick which instructions to edit) -----
        "picker_instruction_list": """
                <div style='font-size:14pt;'>Instruction List</div>
                <div>
                        The list of instruction files in the "Edit Instructions" window.
                </div>
        """,

        "picker_edit_button": """
                <div style='font-size:14pt;'>Edit</div>
                <div>
                        The "Edit" button in the "Edit Instructions" window.
                </div>
        """,

        "picker_cancel_button": """
                <div style='font-size:14pt;'>Cancel</div>
                <div>
                        The "Cancel" button in the "Edit Instructions" window.
                </div>
        """,

        "list_options": """
                <div style='font-size:14pt;'>All Options<br></div>
                <div>
                        Once you load a project this will show all Instruction files currently available. Any Instructions
                        in this section will not be added to your project. However you can choose to add any of these
                        Instructions to your project. Every Instruction you add to your project will allow you to edit the
                        sound effects defined by those Instructions.
                </div>
        """,

        "button_move": """
                <div style='font-size:14pt;'>Move<br></div>
                <div>
                        Will move any Instructions currently selected to the other side. So either All Options to your
                        Project or your project back to All Options.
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
                        The "Save Changes" button on the sound list page (shown while creating
                        or editing instructions).
                </div>
        """,

        "button_cancel_changes": """
                <div style='font-size:14pt;'>Cancel Changes</div>
                <div>
                        The "Cancel Changes" button on the sound list page (shown while creating
                        or editing instructions).
                </div>
        """,

        "button_back": """
                <div style='font-size:14pt;'>Back</div>
                <div>
                        The "Back" button on the sound list page (shown while exploring sounds).
                </div>
        """,

        "browser_radio_indexes": """
                <div style='font-size:14pt;'>Indexes</div>
                <div>
                        The "Indexes" radio button at the top of the sound list page.
                </div>
        """,

        "browser_radio_cutscenes": """
                <div style='font-size:14pt;'>Cutscenes</div>
                <div>
                        The "Cutscenes" radio button at the top of the sound list page.
                </div>
        """,

        "browser_group_header": """
                <div style='font-size:14pt;'>Group Header</div>
                <div>
                        A group header on the sound list page: one per index or cutscene file, showing
                        its name and how many of its sounds are included. Every header shares this text.
                </div>
        """,

        "browser_group_checkbox": """
                <div style='font-size:14pt;'>Group Checkbox</div>
                <div>
                        The checkbox left of a group header on the sound list page (includes or removes
                        the whole group). Every group checkbox shares this text.
                </div>
        """,

        "browser_sound_row": """
                <div style='font-size:14pt;'>Sound Row</div>
                <div>
                        A sound row on the sound list page: one per sound effect. Every row shares this text.
                </div>
        """,

        "browser_sound_checkbox": """
                <div style='font-size:14pt;'>Sound Checkbox</div>
                <div>
                        The checkbox left of a sound row on the sound list page (whether the instructions
                        include that sound). Every sound checkbox shares this text.
                </div>
        """,

        "browser_play_pause": """
                <div style='font-size:14pt;'>Play/Pause</div>
                <div>
                        The play/pause button at the bottom of the sound list page.
                </div>
        """,

        "browser_seek_slider": """
                <div style='font-size:14pt;'>Seek Slider</div>
                <div>
                        The seek slider next to the play/pause button at the bottom of the sound list page.
                </div>
        """,

        # ----- Uploads and cutscene setting -----
        "button_upload_sd_cutscene": """
                <div style='font-size:14pt;'>Upload SD WZSound</div>
                <div>
                        The "Upload SD WZSound" button.
                </div>
        """,

        "button_upload_sd_cutscene_folder": """
                <div style='font-size:14pt;'>Upload SD Cutscene Folder</div>
                <div>
                        The "Upload SD Cutscene Folder" button (takes the place of "Upload SD WZSound"
                        once the SD WZSound is uploaded).
                </div>
        """,

        "button_upload_hd_cutscene": """
                <div style='font-size:14pt;'>Upload HD WZSound</div>
                <div>
                        The "Upload HD WZSound" button.
                </div>
        """,

        "button_upload_hd_cutscene_folder": """
                <div style='font-size:14pt;'>Upload HD Cutscene Folder</div>
                <div>
                        The "Upload HD Cutscene Folder" button (takes the place of "Upload HD WZSound"
                        once the HD WZSound is uploaded).
                </div>
        """,

        "combo_allow_cutscene": """
                <div style='font-size:14pt;'>Allow Cutscene</div>
                <div>
                        The dropdown with "Allow Cutscene Instructions" and "Disallow Cutscene Instructions".
                </div>
        """,

        # ----- Project sounds -----
        "sound_group_header": """
                <div style='font-size:14pt;'>Group Header</div>
                <div>
                        A group header in the sound list: one per instruction file, showing its name
                        and replaced/total count. Every header shares this text.
                </div>
        """,

        "sound_row_button": """
                <div style='font-size:14pt;'>Sound Row</div>
                <div>
                        A sound row in the sound list: one per sound effect, with the red/green dot.
                        Every row shares this text.
                </div>
        """,

        # ----- Player panel (under the sound list while a project is loaded) -----
        "radio_original": """
                <div style='font-size:14pt;'>Original</div>
                <div>
                        The "Original" radio button in the player panel.
                </div>
        """,

        "radio_modified": """
                <div style='font-size:14pt;'>Modified</div>
                <div>
                        The "Modified" radio button in the player panel.
                </div>
        """,

        "panel_replace": """
                <div style='font-size:14pt;'>Replace</div>
                <div>
                        The "Replace" button in the player panel.
                </div>
        """,

        "btn_play_pause": """
                <div style='font-size:14pt;'>Play/Pause</div>
                <div>
                        The play/pause button in the player panel (a triangle while stopped,
                        two bars while playing).
                </div>
        """,

        "seek_slider": """
                <div style='font-size:14pt;'>Seek Slider</div>
                <div>
                        The seek slider next to the play/pause button in the player panel.
                </div>
        """,

        # ----- "Trim Replacement Sound" window (opens after picking a WAV with Replace) -----
        "trim_bar": """
                <div style='font-size:14pt;'>Trim Bar</div>
                <div>
                        The bar in the "Trim Replacement Sound" window: gray is the whole sound,
                        purple is the selected part, which can be dragged.
                </div>
        """,

        "trim_length_slider": """
                <div style='font-size:14pt;'>Length Slider</div>
                <div>
                        The "Length" slider in the "Trim Replacement Sound" window.
                </div>
        """,

        "trim_play_pause": """
                <div style='font-size:14pt;'>Play/Pause</div>
                <div>
                        The play/pause button in the "Trim Replacement Sound" window.
                </div>
        """,

        "trim_seek_slider": """
                <div style='font-size:14pt;'>Seek Slider</div>
                <div>
                        The seek slider next to the play/pause button in the "Trim Replacement Sound" window.
                </div>
        """,

        "trim_cancel_button": """
                <div style='font-size:14pt;'>Cancel</div>
                <div>
                        The "Cancel" button in the "Trim Replacement Sound" window.
                </div>
        """,

        "trim_use_button": """
                <div style='font-size:14pt;'>Use Selection</div>
                <div>
                        The "Use Selection" button in the "Trim Replacement Sound" window.
                </div>
        """,

        # ----- Patching -----
        "patch_sd": """
                <div style='font-size:14pt;'>Patch SD WZSound</div>
                <div>
                        The "Patch SD WZSound" button.
                </div>
        """,

        "load_sd": """
                <div style='font-size:14pt;'>Load SD WZSound Folder</div>
                <div>
                        The "Load SD WZSound Folder" button.
                </div>
        """,

        "patch_hd": """
                <div style='font-size:14pt;'>Patch HD WZSound</div>
                <div>
                        The "Patch HD WZSound" button.
                </div>
        """,

        "load_hd": """
                <div style='font-size:14pt;'>Load HD WZSound Folder</div>
                <div>
                        The "Load HD WZSound Folder" button.
                </div>
        """,

        # ----- "Convert Modified" window -----
        "convert_project_name_input": """
                <div style='font-size:14pt;'>Project Name</div>
                <div>
                        The "Project Name" text box in the "Convert Modified" window.
                </div>
        """,

        "convert_instruction_name_input": """
                <div style='font-size:14pt;'>Instruction File Name</div>
                <div>
                        The "Instruction File Name" text box in the "Convert Modified" window.
                </div>
        """,

        "convert_submit_button": """
                <div style='font-size:14pt;'>Submit</div>
                <div>
                        The "Submit" button in the "Convert Modified" window.
                </div>
        """,

        # ----- Window shown after a project's sounds are set up -----
        "success_close_button": """
                <div style='font-size:14pt;'>Close Window</div>
                <div>
                        The "Close Window" button in the window shown after a project is set up.
                </div>
        """,

        # ----- Windows shown after patching -----
        "patch_sd_done_open_button": """
                <div style='font-size:14pt;'>Open WZSound Location</div>
                <div>
                        The "Open WZSound Location" button in the "WZSound SD Patch Applied" window.
                </div>
        """,

        "patch_sd_done_close_button": """
                <div style='font-size:14pt;'>Close</div>
                <div>
                        The "Close" button in the "WZSound SD Patch Applied" window.
                </div>
        """,

        "patch_hd_done_open_button": """
                <div style='font-size:14pt;'>Open WZSoundHD Location</div>
                <div>
                        The "Open WZSoundHD Location" button in the "WZSound HD Patch Applied" window.
                </div>
        """,

        "patch_hd_done_close_button": """
                <div style='font-size:14pt;'>Close</div>
                <div>
                        The "Close" button in the "WZSound HD Patch Applied" window.
                </div>
        """,
    }
