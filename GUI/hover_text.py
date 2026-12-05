def get_hover_descriptions() -> dict[str, str]:
	return {
        "button_create_project": """
                <div style='font-size:14pt;'>Create SD Project</div>
                <div>
                        This button will create a new project with a name you give it.
                        This is to be used if you want a completely new project.
                        If you already have a modified WZSound that you edited in the past,
                        try looking at the, '<b>Convert Modified SD WZSound to Project,</b>' instead.
                </div>
                <br>
                <div>
                        After you create a project you will be able to load the project in the
                        future with the, '<b>Load SD Project,</b>' button.
                </div>
                <br>
                <div>
                        Try to name your project something that makes it clear what it is for.
                        For example, if you are making a WZSound where you replaced Link's voice
                        with Mario's voice, you could call it something like: 'Mario Voice Pack.'
                </div>
        """,

        "button_convert_project": """
                <div style='font-size:14pt;'>Convert Modified WZSound to Project</div>
                <div>
                        This button lets you convert a previously modified WZSound (SD or HD) into a project
                        folder. Use this if you've already edited a WZSound file in the past and want to bring
                        that work into the patcher system without starting over. The version (SD or HD) is
                        detected automatically from the file size.
                </div>
                <br>
                <div>
                        It finds your changes by comparing each sound's data hash in your file against the
                        known original, so no original copy is needed. It then creates an 'RWAV Instruction'
                        file describing which sounds changed and automatically builds a BRWSD Project already
                        filled with the sounds you replaced.
                </div>
                <br>
                <div>
                        From there you can add more 'RWAV Instruction' files to replace even more sounds, then
                        '<b>Patch SD WZSound</b>' or '<b>Patch HD WZSound.</b>'
                </div>
        """,

        "button_load_project": """
                <div style='font-size:14pt;'>Load SD Project</div>
                <div>
                        Use this button to open an existing project you previously created or converted.
                        Once loaded, you can: <br>
                        '<b>Create, Edit, Move, RWAV Extraction Instructions</b>',<br>
                        '<b>Create SD WZSound Patcher Instructions</b>',<br>
                        '<b>Patch SD WZSound</b>',<br>
                        '<b>Patch HD WZSound</b>',
                </div>
                <br>
                <div>
                        In the case you have multiple projects. You will load your project by selecting it
                        via a dropdown. The dropdown will be sorted by, 'last modified.'
                </div>
        """,

        "list_options": """
                <div style='font-size:14pt;'>Excluded RWAV Instructions</div>
                <div>
                        This list contains a bunch of instruction files. These instruction files
                        explain what RWAVs to extract from what indexes. They are given names to
                        represent what types of sounds they will extract. For example, 'Link Sound Effects,'
                        will extract all of Link's sound effects into your project BRWSD if included.
                </div>
                <br>
                <div>
                        This list is the <b>EXCLUDED</b> list. This means it will not try to extract these
                        sounds. If you want any of these sounds to be added to your project, you can click
                        on them and then hit the, 'Move,' button to move it to the included list.
                </div>
        """,

        "list_project": """
                <div style='font-size:14pt;'>Included RWAV Instructions</div>
                <div>
                        This list contains a bunch of instruction files. These instruction files
                        explain what RWAVs to extract from what indexes. They are given names to
                        represent what types of sounds they will extract. For example, 'Link Sound Effects,'
                        will extract all of Link's sound effects into your project BRWSD if included.
                </div>
                <br>
                <div>
                        This list is the <b>INCLUDED</b> list. Any instructions in this list
                        will be applied to your project when you click, '<b>Create SD Project BRWSD.</b>'
                        If you don't have anything in this list at all, you won't be allowed to press
                        that button because you would be creating an empty project. If you wish to remove
                        something from the included list, you can select the item then click the, 'Move,'
                        button to move it to the excluded list.
                </div>
                <br>
                <div>
                        If your project was created from the, '<b>Convert Modified SD WZSound to Project,</b>'
                        button, it will automatically have an instruction file with the name you gave.
                </div>
        """,

        "button_create_instructions": """
                <div style='font-size:14pt;'>Create Instructions</div>
                <div>
                        Creates a new instruction file that can be used to define what RWAVs should be
                        added to your BRWSD Project when included. You only need to create instructions
                        if there are currently no instruction files that extract the RWAVs you want.
                </div>
        """,

        "button_edit_instructions": """
                <div style='font-size:14pt;'>Edit Instructions</div>
                <div>
                        Allows you to edit an instruction file.
                        It will open an explorer window showing all the instruction yaml files. You can select
                        the yaml you want to edit. You only need to edit instructions if the instruction
                        file is not extracting all the RWAVs it should.
                </div>
                <br>
                <div>
                        Keep in mind that any DEFAULT
                        instruction files may be written over if you update the program. If you think
                        a default instruction file is not extracting everything it should, ask <b>@RayStormThunder</b>
                        in the SSR or SSHDR server and I will look into it.
                </div>
        """,

        "text_yaml_edit": """
                <div style='font-size:14pt;'>YAML Instructions</div>
                <div>
                        This is a YAML file that is used to tell the program what RWAVs to
                        extract from what indexes. If you go to the root folder, (The folder
                        that contains the exe,) you will see a folder called "Indexes."
                        This folder is a collection of BRWSD files with every RWAV from
                        the WZSound. You can open up any of these files with Brawlcrate
                        and listen to the sounds. It is important to note that when going
                        through indexes in brawlcrate, all RWAVs will have names of Audio[#]
                        where '#' is a number. As such, RWAVs will be referred to as Audio[#].
                </div>
                <br>
                <div>
                        There is some documentation of what sounds are in what indexes here: <br>
                        <a href="https://docs.google.com/spreadsheets/d/1DCLMLXRMok6Iyk0BDTjtdBkzT1k1zQvzSfZXEwR0kiE/edit?gid=1359457321#gid=1359457321">
                                InstructionPatcherIndex - Google Spreadsheet
                        </a>
                        <br>
                        You want to go to the tab called, 'InstructionPatcherIndex,' NOT the one called 'WZSoundIndex.'
                        This has some, but not all, documentation of what types of sounds are in that index. This can
                        make it easier to find specific sound effects.
                </div>
                <br>
                <div>
                        Sounds are extracted by stating an Index, like Index_005. Then giving a series of Audio[#] or
                        range of Audio[#] For example:<br><br>
                        Index_004:<br>
                            - 1<br>
                            - 3 - 7<br><br>
                        This will extract the Audio[#] 1, 3, 4, 5, 6, 7 from Index_004. You could also simply put "- All"
                        if you wish to extract everything from that Index.
                </div>
        """,

        "button_save_changes": """
                <div style='font-size:14pt;'>Save Changes</div>
                <div>
                        This will save the changes made to the yaml. If you were creating an instruction file, a new file
                        will show up in your list with the name you gave. If you were editing an instruction file, that file
                        will now extract audio based on your new yaml changes.
                </div>
        """,

        "button_cancel_changes": """
                <div style='font-size:14pt;'>Cancel Changes</div>
                <div>
                        Will discard all progress made. If you were creating an instruction file, no instruction file
                        will be created or show up in your list. If you were editing an instruction file, that file
                        will remain unchanged.
                </div>
        """,

        "button_create_brwsd": """
                <div style='font-size:14pt;'>Setup Project</div>
                <div>
                        Extracts every sound effect from the current RWAV Extraction Instructions and
                        decodes it to a ".wav" file in the project's "OriginalWavs" folder. It then fills
                        the list below with one row per sound effect.
                </div>
                <br>
                <div>
                        For each row you can play the original sound, press "Replace" to swap in your own
                        ".wav", and play your replacement. A replacement is only accepted if, once encoded
                        back to ADPCM, it is not larger than the original sound effect.
                </div>
        """,

        "button_load_brwsd_folder": """
                <div style='font-size:14pt;'>Load Project Folder</div>
                <div>
                        This just opens the project folder (which contains the "OriginalWavs" and
                        "ModifiedWavs" sound folders).
                </div>
        """,

        "patch_sd": """
                <div style='font-size:14pt;'>Patch SD WZSound</div>
                <div>
                        Writes each of your replaced sounds (already encoded to ADPCM RWAV) into a
                        copy of the SD WZSound at the positions recorded in the sound table, including
                        every identical copy. The file is rebuilt around the new data, so a replacement
                        can be larger or smaller than the original.
                </div>
        """,

        "patch_hd": """
                <div style='font-size:14pt;'>Patch HD WZSound</div>
                <div>
                        This will ask for the HD WZSound file if you haven't provided it before.
                        If you haven't provided it before, then it will also have to extract all the
                        indexes.
                </div>
                <br>
                <div>
                        It will then search the entire file for each unmodified RWAV file, and then
                        for each RWAV found, it will insert your modified RWAV at that location.
                        Due to the fact it has to search the entire 2GB file as many times as there
                        are modified RWAVs. This process can take awhile to complete.
                </div>
        """,

        "load_hd": """
                <div style='font-size:14pt;'>Load HD WZSound</div>
                <div>
                        This just opens the folder in which the HD, 'WZSound' file lies.
                </div>
        """,

        "load_sd": """
                <div style='font-size:14pt;'>Load SD WZSound</div>
                <div>
                        This just opens the folder in which the SD, 'WZSound' file lies.
                </div>
        """,

        "button_upload_sd_cutscene": """
                <div style='font-size:14pt;'>Upload SD Cutscenes</div>
                <div>
                        This asks for the "demo" folder which is located next to where the WZSound file is found in the game files. 
						It asks for SD version of the file. Once you give it the demo folder the program will now modify demo
						files and include it inside your output. 
                </div>
        """,

        "button_upload_hd_cutscene": """
                <div style='font-size:14pt;'>Upload HD Cutscenes</div>
                <div>
                        This asks for the "demo" folder which is located next to where the WZSound file is found in the game files. 
						It asks for HD version of the file. Once you give it the demo folder the program will now modify demo
						files and include it inside your output. 
                </div>
        """,

        "button_move": """
                <div style='font-size:14pt;'>[CHANGE] Button</div>
        """,

        "button_upload_sd_cutscene_folder": """
                <div style='font-size:14pt;'>[CHANGE] Button</div>
        """,

        "button_upload_hd_cutscene_folder": """
                <div style='font-size:14pt;'>[CHANGE] Button</div>
        """,

        "checkbox_reduce_hd": """
                <div style='font-size:14pt;'>[CHANGE] Checkbox</div>
        """,

        # Sound list: one header per instruction file, one row per sound.
        "sound_group_header": """
                <div style='font-size:14pt;'>[CHANGE] Button</div>
        """,

        "sound_row_button": """
                <div style='font-size:14pt;'>[CHANGE] Button</div>
        """,

        # Player panel under the sound list.
        "radio_original": """
                <div style='font-size:14pt;'>[CHANGE] Radio Button</div>
        """,

        "radio_modified": """
                <div style='font-size:14pt;'>[CHANGE] Radio Button</div>
        """,

        "panel_replace": """
                <div style='font-size:14pt;'>[CHANGE] Button</div>
        """,

        "btn_play": """
                <div style='font-size:14pt;'>[CHANGE] Button</div>
        """,

        "btn_pause": """
                <div style='font-size:14pt;'>[CHANGE] Button</div>
        """,

        "seek_slider": """
                <div style='font-size:14pt;'>[CHANGE] Slider</div>
        """,

        # "Convert Modified" window.
        "convert_project_name_input": """
                <div style='font-size:14pt;'>[CHANGE] Text Input</div>
        """,

        "convert_instruction_name_input": """
                <div style='font-size:14pt;'>[CHANGE] Text Input</div>
        """,

        "convert_submit_button": """
                <div style='font-size:14pt;'>[CHANGE] Button</div>
        """,

        # Window shown after a project is set up.
        "success_open_project_button": """
                <div style='font-size:14pt;'>[CHANGE] Button</div>
        """,

        "success_close_button": """
                <div style='font-size:14pt;'>[CHANGE] Button</div>
        """,

        # Windows shown after patching.
        "patch_sd_done_open_button": """
                <div style='font-size:14pt;'>[CHANGE] Button</div>
        """,

        "patch_sd_done_close_button": """
                <div style='font-size:14pt;'>[CHANGE] Button</div>
        """,

        "patch_hd_done_open_button": """
                <div style='font-size:14pt;'>[CHANGE] Button</div>
        """,

        "patch_hd_done_close_button": """
                <div style='font-size:14pt;'>[CHANGE] Button</div>
        """,

        "combo_allow_cutscene": """
                <div style='font-size:14pt;'>Allow Cutscenes</div>
                <div>
                        Allows your project to either respect the demo folder or not. If you Allow Cutscene Instructions then your project will
						contain sound effects from the Cutscene files. If you disallow it then your project will only be
						from the WZSound.
                </div>
        """
    }
