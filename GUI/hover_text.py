def get_hover_descriptions() -> dict[str, str]:
	return {
        # ----- Top of the main window -----
        "button_create_project": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Create Project" button.
                </div>
        """,

        "button_load_project": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Load Project" button.
                </div>
        """,

        "button_convert_project": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Convert Modified WZSound to Project" button.
                </div>
        """,

        "button_settings": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The settings (&#9967;) button at the far right of the top row.
                </div>
        """,

        # ----- "Settings" window -----
        "settings_hide_descriptions": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Hide Descriptions" checkbox in the "Settings" window.
                </div>
        """,

        "settings_reduce_hd": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Reduce HD Output" checkbox in the "Settings" window.
                </div>
        """,

        "settings_auto_play": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Auto Play on Click" checkbox in the "Settings" window.
                </div>
        """,

        "settings_start_on_modified": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Start on Modified" checkbox in the "Settings" window.
                </div>
        """,

        "settings_start_expanded": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Start Expanded" checkbox in the "Settings" window.
                </div>
        """,

        "settings_close_button": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Close" button in the "Settings" window.
                </div>
        """,

        # ----- Instruction lists page -----
        "button_create_instructions": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Create Instructions" button.
                </div>
        """,

        "button_edit_instructions": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Edit Instructions" button.
                </div>
        """,

        "button_explore_sounds": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Explore Sounds" button.
                </div>
        """,

        # ----- "Edit Instructions" window (pick which instructions to edit) -----
        "picker_instruction_list": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The list of instruction files in the "Edit Instructions" window.
                </div>
        """,

        "picker_edit_button": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Edit" button in the "Edit Instructions" window.
                </div>
        """,

        "picker_cancel_button": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Cancel" button in the "Edit Instructions" window.
                </div>
        """,

        "list_options": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The list under "All Options" (instruction files that are not in the project).
                </div>
        """,

        "button_move": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "&lt;-Move-&gt;" button between the two instruction lists.
                </div>
        """,

        "list_project": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The list under the project name (instruction files that are in the project).
                </div>
        """,

        # ----- Sound list page (creating or editing instructions, exploring sounds) -----
        "button_save_changes": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Save Changes" button on the sound list page (shown while creating
                        or editing instructions).
                </div>
        """,

        "button_cancel_changes": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Cancel Changes" button on the sound list page (shown while creating
                        or editing instructions).
                </div>
        """,

        "button_back": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Back" button on the sound list page (shown while exploring sounds).
                </div>
        """,

        "browser_radio_indexes": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Indexes" radio button at the top of the sound list page.
                </div>
        """,

        "browser_radio_cutscenes": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Cutscenes" radio button at the top of the sound list page.
                </div>
        """,

        "browser_group_header": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        A group header on the sound list page: one per index or cutscene file, showing
                        its name and how many of its sounds are included. Every header shares this text.
                </div>
        """,

        "browser_group_checkbox": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The checkbox left of a group header on the sound list page (includes or removes
                        the whole group). Every group checkbox shares this text.
                </div>
        """,

        "browser_sound_row": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        A sound row on the sound list page: one per sound effect. Every row shares this text.
                </div>
        """,

        "browser_sound_checkbox": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The checkbox left of a sound row on the sound list page (whether the instructions
                        include that sound). Every sound checkbox shares this text.
                </div>
        """,

        "browser_play_pause": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The play/pause button at the bottom of the sound list page.
                </div>
        """,

        "browser_seek_slider": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The seek slider next to the play/pause button at the bottom of the sound list page.
                </div>
        """,

        # ----- Uploads and cutscene setting -----
        "button_upload_sd_cutscene": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Upload SD WZSound" button.
                </div>
        """,

        "button_upload_sd_cutscene_folder": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Upload SD Cutscene Folder" button (takes the place of "Upload SD WZSound"
                        once the SD WZSound is uploaded).
                </div>
        """,

        "button_upload_hd_cutscene": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Upload HD WZSound" button.
                </div>
        """,

        "button_upload_hd_cutscene_folder": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Upload HD Cutscene Folder" button (takes the place of "Upload HD WZSound"
                        once the HD WZSound is uploaded).
                </div>
        """,

        "combo_allow_cutscene": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The dropdown with "Allow Cutscene Instructions" and "Disallow Cutscene Instructions".
                </div>
        """,

        # ----- Project sounds -----
        "button_create_brwsd": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Setup Project" button.
                </div>
        """,

        "button_load_brwsd_folder": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Load Project Folder" button.
                </div>
        """,

        "sound_group_header": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        A group header in the sound list: one per instruction file, showing its name
                        and replaced/total count. Every header shares this text.
                </div>
        """,

        "sound_row_button": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        A sound row in the sound list: one per sound effect, with the red/green dot.
                        Every row shares this text.
                </div>
        """,

        # ----- Player panel (under the sound list while a project is loaded) -----
        "radio_original": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Original" radio button in the player panel.
                </div>
        """,

        "radio_modified": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Modified" radio button in the player panel.
                </div>
        """,

        "panel_replace": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Replace" button in the player panel.
                </div>
        """,

        "btn_play_pause": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The play/pause button in the player panel (a triangle while stopped,
                        two bars while playing).
                </div>
        """,

        "seek_slider": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The seek slider next to the play/pause button in the player panel.
                </div>
        """,

        # ----- "Trim Replacement Sound" window (opens after picking a WAV with Replace) -----
        "trim_bar": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The bar in the "Trim Replacement Sound" window: gray is the whole sound,
                        purple is the selected part, which can be dragged.
                </div>
        """,

        "trim_length_slider": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Length" slider in the "Trim Replacement Sound" window.
                </div>
        """,

        "trim_play_pause": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The play/pause button in the "Trim Replacement Sound" window.
                </div>
        """,

        "trim_seek_slider": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The seek slider next to the play/pause button in the "Trim Replacement Sound" window.
                </div>
        """,

        "trim_cancel_button": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Cancel" button in the "Trim Replacement Sound" window.
                </div>
        """,

        "trim_use_button": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Use Selection" button in the "Trim Replacement Sound" window.
                </div>
        """,

        # ----- Patching -----
        "patch_sd": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Patch SD WZSound" button.
                </div>
        """,

        "load_sd": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Load SD WZSound Folder" button.
                </div>
        """,

        "patch_hd": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Patch HD WZSound" button.
                </div>
        """,

        "load_hd": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Load HD WZSound Folder" button.
                </div>
        """,

        # ----- "Convert Modified" window -----
        "convert_project_name_input": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Project Name" text box in the "Convert Modified" window.
                </div>
        """,

        "convert_instruction_name_input": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Instruction File Name" text box in the "Convert Modified" window.
                </div>
        """,

        "convert_submit_button": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Submit" button in the "Convert Modified" window.
                </div>
        """,

        # ----- Window shown after a project's sounds are set up -----
        "success_open_project_button": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Open BRWSD Project" button in the window shown after a project is set up.
                </div>
        """,

        "success_close_button": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Close Window" button in the window shown after a project is set up.
                </div>
        """,

        # ----- Windows shown after patching -----
        "patch_sd_done_open_button": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Open WZSound Location" button in the "WZSound SD Patch Applied" window.
                </div>
        """,

        "patch_sd_done_close_button": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Close" button in the "WZSound SD Patch Applied" window.
                </div>
        """,

        "patch_hd_done_open_button": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Open WZSoundHD Location" button in the "WZSound HD Patch Applied" window.
                </div>
        """,

        "patch_hd_done_close_button": """
                <div style='font-size:14pt;'>[CHANGE]</div>
                <div>
                        The "Close" button in the "WZSound HD Patch Applied" window.
                </div>
        """,
    }
