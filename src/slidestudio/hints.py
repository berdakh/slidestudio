"""Shared, offline control descriptions for tooltips and the command guide."""


def clean(label):
    return " ".join(
        label.replace("&&", " and ").replace("&", "").strip(" …＋+").split()
    ).casefold()


HINTS = {}


def describe(names, text):
    for name in names.split("|"):
        HINTS[clean(name)] = text


describe("File", "Create, open, save or export a lecture project.")
describe("Edit", "Undo edits, manage selections or change clip timing.")
describe("View", "Show panels, adjust the canvas or choose a working layout.")
describe(
    "Local AI", "Run installed models locally for narration, captions and animation."
)
describe("Lecture", "Import a deck, edit speaker notes or generate narration.")
describe("Workspace", "Arrange panels and save the layout you prefer.")
describe(
    "Settings", "Check hardware, install optional components and configure performance."
)
describe("Error logs", "Review recent local errors and warnings. Search, copy or save the entries shown.")
describe("Help", "Learn the editor, look up commands or check the installed version.")
describe("Home", "Create slides, insert objects and arrange your selection.")
describe("Insert", "Add text, pictures, video, equations or scientific illustrations.")
describe("Record", "Capture your screen, camera or microphone on the current slide.")
describe("Animate", "Give objects motion and add transitions between slides.")
describe("Review", "Check your lecture, inspect versions and test the system.")
describe("Publish", "Export a video, subtitles, slides or course materials.")
describe("Design", "Change slide layout, backgrounds, colors and stacking order.")
describe(
    "Start|Project dashboard",
    "Browse recent lectures, templates and the starter project.",
)
describe(
    "New|New project",
    "Start a blank lecture in this tab. Save any edits you want to keep.",
)
describe(
    "New tab", "Start a separate lecture and keep this project open. Playback stops."
)
describe(
    "Open tab", "Open another project’s manifest.json without replacing this lecture."
)
describe(
    "Open|Project",
    "Open an existing SlideStudio project by selecting its manifest.json.",
)
describe("Save", "Save this project and its media. Choose a folder on the first save.")
describe("Close tab", "Close the current project. The last tab returns to Start.")
describe("Save as", "Save an editable project copy or export slide snapshots to PowerPoint or PDF.")
describe("Undo", "Reverse the last edit in this tab.")
describe("Redo", "Reapply the edit you just undid.")
describe(
    "Open deck|New from PowerPoint or Beamer PDF",
    "Turn a presentation into a new lecture. Choose an empty project folder.",
)
describe("Import slides", "Insert pages from a PowerPoint or PDF into this lecture.")
describe(
    "Layout|New slide with layout",
    "Choose a layout with editable placeholders for a new slide.",
)
describe("Title slide", "Create an opening slide with title and subtitle placeholders.")
describe("Title only", "Create a slide with a heading and room for your own objects.")
describe("Title and content", "Create a heading and an editable main point.")
describe("Two columns", "Place two ideas side by side under one heading.")
describe(
    "Duplicate|Duplicate slide|Duplicate current slide",
    "Copy the slide and its layers so you can edit the copy separately.",
)
describe("↑", "Move this slide one place earlier in the lecture.")
describe("↓", "Move this slide one place later in the lecture.")
describe("Delete slide|Remove", "Remove the selected slide from the lecture.")
describe("Set section", "Group selected slides under a section name.")
describe(
    "Skip in full MP4",
    "Keep these slides in the project and omit them from the full video.",
)
describe("Include in full MP4", "Restore these slides to the full video export.")
describe("Cut", "Move selected slides or objects to the clipboard.")
describe("Copy", "Copy the selection for reuse here or in another tab.")
describe("Paste", "Insert the clipboard contents at the current editing location.")
describe("Text|Insert text box", "Add a text box. Double-click its text to edit it.")
describe("Edit text", "Type on the canvas. Ctrl+Enter applies edits and Esc cancels.")
describe("Rectangle", "Draw a rectangular layer for a panel or callout.")
describe("Ellipse", "Add a circular or oval shape to the canvas.")
describe(
    "Image|Insert image|Import image", "Choose a picture and add it as a movable layer."
)
describe(
    "Import|Import onto current slide|Video on this slide|Video / audio",
    "Add local media as a timed layer on this slide.",
)
describe(
    "Video slide|Video on new slide|Import as new slides",
    "Create a new slide for each selected media file.",
)
describe("Insert on slide", "Place the selected library asset on this slide.")
describe("Replace", "Choose a new source for the selected media layer.")
describe("Crop", "Hide a percentage of the picture around its edges.")
describe("Reset crop", "Reveal the full picture again.")
describe(
    "Background|Slide background", "Choose the fill color behind this slide’s layers."
)
describe("Slide design", "Choose a visual style for the presentation.")
describe(
    "Color|Layer color|Text color",
    "Choose a new color for the selected object or text.",
)
describe("Font|Font family", "Choose a typeface for the selected text.")
describe("Font size", "Change the size of the selected text.")
describe("Line spacing", "Adjust the distance between lines of text.")
describe("Bold", "Toggle heavier lettering to emphasize a term.")
describe("Italic", "Toggle slanted lettering on the selection.")
describe("Underline", "Add or remove a line under selected text.")
describe("Clear emphasis", "Remove emphasis formatting from selected text.")
describe("Bullets", "Turn separate lines into a list or remove their bullets.")
for alignment in ("Left", "Center", "Right"):
    describe(
        alignment + "|Align " + alignment,
        "Align text to the " + alignment.lower() + " of its box.",
    )
describe("Copy style", "Remember the current layer’s color and typography.")
describe("Apply style", "Apply the last copied style to the selected layer.")
describe("Raise|Bring forward", "Move the selected layer in front of the next layer.")
describe("Lower|Send backward", "Move the selected layer behind the preceding layer.")
describe("Align", "Line up selected objects or distribute their spacing evenly.")
describe("Layers", "Inspect the stacking order and select an object behind another.")
describe(
    "Properties", "Change the selected object’s position, dimensions or appearance."
)
describe("Media", "Browse project assets and reuse them on a slide.")
describe(
    "Lock / unlock", "Protect the selection from editing or unlock it to make changes."
)
describe("Show / hide", "Toggle the selected layer’s visibility without deleting it.")
describe("Delete layer|Delete selection", "Remove selected objects from the slide.")
describe(
    "Insert or edit equation",
    "Typeset a mathematical expression with the built-in math renderer.",
)
describe("LaTeX", "Typeset a formula using the local TeX installation.")
describe("Edit equation", "Reopen the source formula and update its rendering.")
describe("Copy formula", "Copy the equation source as text for reuse.")
describe("Read equation", "Turn math notation into words you can use in the script.")
describe(
    "Science lab", "Build editable illustrations of scientific signals and concepts."
)
describe(
    "Create Manim slide",
    "Render a mathematical animation from a supported local template.",
)
describe(
    "Script|Narration script",
    "Write what the narrator should say. Start each point on a new line.",
)
describe("Edit script", "Edit the current slide’s speaker notes.")
describe(
    "Draft scripts",
    "Generate scripts from slides and review the drafts before applying.",
)
describe(
    "Restore script",
    "Bring back the script saved before the last generated replacement.",
)
describe(
    "Voice Studio", "Review the spoken form of the script and pronunciation choices."
)
describe(
    "Voice settings",
    "Adjust speaking rate, pauses between slides and points, and pronunciations.",
)
describe(
    "Pointer targets",
    "Choose what the pointer and highlight show during each sentence of this slide.",
)
describe("Narrator voice", "Choose the voice to use for generated speech.")
describe(
    "Preview voice", "Listen to a short sample before generating a full narration."
)
describe(
    "Narrate|Narrate this slide|Narrate script|Generate narration",
    "Generate speech from the current script using a local voice.",
)
describe(
    "Narrate all slides with scripts",
    "Generate audio for slides with notes. Slides without scripts are skipped.",
)
describe(
    "Retake sentence",
    "After Produce lecture, replace one sentence and keep the other takes.",
)
describe(
    "Produce lecture", "Build timed narration with optional captions and visual cues."
)
describe(
    "Whisper captions for selected clip",
    "Select a clip with speech and transcribe it locally into timed captions.",
)
describe("Record my voice", "Record a microphone take for this slide.")
describe("● Record", "Choose sources and record a new take starting at the playhead.")
describe(
    "Record from start of slide", "Move to frame zero and open the recording controls."
)
describe("Presenter", "Configure a camera overlay and presenter tools.")
describe("Test X11", "Check screen capture on an X11 desktop.")
describe("Test Wayland", "Check the Wayland screen sharing and PipeWire requirements.")
describe(
    "Diagnostics|Recording diagnostics",
    "Inspect recording devices, session type and available encoders.",
)
describe("Play / Pause", "Start or pause playback at the playhead.")
describe("Play slide from start", "Preview the current slide from frame zero.")
describe("Play through", "Continue playback into the following slides.")
describe("◀", "Move the playhead back one frame.")
describe("▶", "Move the playhead forward one frame.")
describe("Playhead in frames", "Drag to preview a different time on this slide.")
describe("Snap", "Align clip edges to nearby timing points while dragging.")
describe("Marker", "Mark this moment so you can return to it.")
describe("Jump to marker", "Move the playhead to a saved marker.")
describe("Clip settings", "Adjust the selected clip’s timing and playback options.")
describe("Split", "Split at the playhead, or at both edges of a selected audio range.")
describe("Ripple delete", "Remove the selected clip and close the time gap.")
describe("Link", "Group selected clips so they can move together.")
describe("Unlink", "Let previously linked clips move independently.")
describe("Speed", "Change playback rate and the duration of the selected clip.")
describe("Freeze", "Hold a video frame at the current time.")
describe(
    "Detach audio", "Separate the soundtrack from a video for independent editing."
)
describe("Audio mixer", "Balance audio levels and monitor the individual tracks.")
describe("Mute", "Silence this track without deleting its audio.")
describe("Solo", "Listen to the selected track in isolation.")
describe("Show waveform", "Inspect changes in volume over the length of the clip.")
describe(
    "Transcript cuts",
    "Select transcribed speech to remove the corresponding media segments.",
)
describe("Enhance voice", "Process a speech recording for clearer sound.")
describe("Reduce background noise", "Suppress steady noise in the selected audio.")
describe("Trim silence", "Shorten quiet gaps in the selected recording.")
describe(
    "Set or remove animation",
    "Choose a motion effect for the current object or clear its effect.",
)
describe(
    "Suggest animation",
    "Use a local model to match a description to a supported motion effect.",
)
describe(
    "Set keyframe",
    "Store the object’s position and size at the playhead for animation.",
)
describe("Clear keys", "Remove keyframes from the selected layer.")
describe("Slide fade", "Fade the slide at its boundaries.")
describe("Crossfade", "Blend overlapping clips for a smoother transition.")
describe("Present", "Show slides from the current slide with private speaker notes on a separate display.")
describe("Present from start", "Start a live slide show from the first visible slide.")
describe("Quality check", "Find potential project issues before you export.")
describe("Instructor drafts", "Prepare teaching materials for instructor review.")
describe("Chapters", "Review lecture sections and chapter markers.")
describe("Versions", "Inspect previously saved versions of this project.")
describe("Recover", "Open an autosaved lecture after an interruption.")
describe("Project tools", "Manage project files and check referenced media.")
describe("Models", "Inspect, verify or install optional local models.")
describe("Performance", "Choose processing options and test available video encoders.")
describe(
    "GPU and AI Setup",
    "Scan hardware, install missing components and test the local models.",
)
describe(
    "Scan again",
    "Refresh the hardware and dependency report without installing anything.",
)
describe(
    "Detect, Install and Test",
    "Review dependencies, install missing components and verify each model.",
)
describe("Test all", "Run installed model checks without downloading files.")
describe("Stop download", "Discard this partial download and keep completed files.")
describe(
    "Stop after step", "Wait for the current operation to finish, then stop setup."
)
describe("Copy report", "Copy the setup log to the clipboard for troubleshooting.")
describe(
    "Publishing center",
    "Prepare lecture delivery files including video and learning resources.",
)
describe("Lecture Director", "Plan narration and production for a presentation.")
describe(
    "AI Studio", "Prepare projects, local voices and captions for batch production."
)
describe(
    "Teaching assistant",
    "Draft teaching material from the current slide and its notes.",
)
describe("Courses", "Organize lectures and prepare course materials for students.")
describe(
    "Export MP4|Export slide, range or lecture|Video",
    "Render the current slide, a range or a complete lecture as video.",
)
describe("Export queue", "Monitor pending video jobs and cancel a render if needed.")
describe("Export SRT", "Save timed captions in a separate subtitle file.")
describe("Slides PDF|All slides • PDF", "Export the complete deck as PDF pages.")
describe(
    "Slides PPTX|All slides • PowerPoint",
    "Export the deck as a PowerPoint presentation.",
)
describe("Slide PNG|Current slide • PNG", "Save this slide as a still image.")
describe(
    "Current slide • PDF|Current slide • PowerPoint",
    "Export this slide only in the chosen format.",
)
describe("Export slides", "Save slides as still images, PDF or PowerPoint.")
describe("Fit|Fit 100%|Fit slide", "Fit and center the entire slide (Ctrl+0). Scroll on the canvas to zoom.")
describe("Center slide", "Center the slide at the current zoom (Ctrl+Shift+0). Middle-drag to pan when enlarged.")
describe("Grid", "Show alignment guides on the canvas. They stay out of the video.")
describe("Rulers", "Show or hide position scales around the slide.")
describe(
    "Reset panels|Reset layout",
    "Return the workspace panels to their original positions.",
)
describe("Panels", "Choose which editor panels take up space on screen.")
describe("First-time tour", "Reopen the step-by-step introduction to the SlideStudio workspace.")
describe(
    "Slides|Lecture slides", "Select a slide or drag thumbnails to reorder the lecture."
)
describe(
    "Slide studio", "Show the right panel for narration, properties, layers and media."
)
describe("Timeline", "Show layers over time and control when each clip appears.")
describe("Detach timeline", "Float the timeline in its own window or dock it again.")
describe("Send timeline to display", "Move the timeline to another screen.")
describe("Workspace presets", "Choose a panel arrangement for a specific task.")
describe(
    "Save layout|Save current layout as",
    "Remember this panel arrangement for later use.",
)
describe("Restore layout|Custom layouts", "Reopen a saved workspace arrangement.")
describe(
    "Light mode|Dark mode",
    "Change editor colors without changing your slide backgrounds.",
)
describe("High contrast", "Increase the visual contrast of editor controls.")
describe("Focus mode", "Reduce surrounding controls to concentrate on the slide.")
describe("Menu bar|Menu|Show menu", "Toggle the top menu. Ctrl+Shift+M brings it back.")
describe(
    "Tabs only|Expand ribbon",
    "Toggle the command strip with Ctrl+F1 while keeping tab names visible.",
)
describe(
    "Find   Ctrl+K|Find a command",
    "Search commands by name and assign keyboard shortcuts.",
)
describe("Quick start", "Read the short checklist for your first video lecture.")
describe(
    "Tutorial and command guide",
    "Explore each panel or find a control by name or purpose.",
)
describe("About SlideStudio", "Check the installed application version.")
describe("Back", "Go to the preceding topic.")
describe("Next", "Continue to the following topic.")
describe("Close", "Close this window and return to the editor.")
describe("Cancel", "Dismiss this dialog without applying changes.")
describe("Apply equation", "Render the expression and place it on the slide.")
describe("Select all", "Select all text for copying or replacement.")
describe("Clear", "Remove the contents of this field.")
for name, task in {
    "Presentation": "slide design",
    "Video editing": "editing clips on the timeline",
    "Narration": "writing and voicing scripts",
    "Recording": "capturing a take",
    "Scientific": "equations and diagrams",
    "AI production": "local AI tools",
}.items():
    describe(name, f"Arrange the workspace for {task}.")

describe(
    "Ribbon|Toggle entire ribbon",
    "Hide or restore both rows, including the tab names. Press Ctrl+Shift+R to bring them back.",
)
describe(
    "New slide", "Insert a new slide after this one. Use Layout to choose placeholders."
)
describe("Blank", "Add an empty slide without any text placeholders.")
describe("Float", "Move this panel into its own window or dock it again.")
describe(
    "Scroll Left|Scroll Right",
    "Reveal additional tabs that do not fit across the window.",
)
describe(
    "Toggle Inspector",
    "Show or hide the right panel for narration, layers and properties.",
)
describe("Pin", "Keep the current inspector panel open when you change ribbon tabs.")
describe(
    "Open starter project  •  15 s",
    "Try editing a short example with pictures, sound and video.",
)
describe(
    "Back to editor", "Return to the current lecture without opening another project."
)
describe("New lecture", "Start a lecture with a blank project.")
describe(
    "Import PPTX or PDF|Open PowerPoint or PDF",
    "Start a new lecture from presentation pages and available notes.",
)
describe("Open project", "Open a project folder by selecting its manifest.json file.")
describe(
    "Remove from list",
    "Remove the shortcut from Recent projects. The project files stay on disk.",
)
describe(
    "Save voice settings",
    "Use these choices for future narration. Regenerate existing takes to hear changes.",
)
describe(
    "Reading pace",
    "Natural reads like a person, with a pause after every sentence. Manual uses your own rate and pauses.",
)
describe("Thumbnail width", "Drag to resize the slide previews on the left.")
describe(
    "Between slides",
    "Hold the current slide after speech ends. Longer media still plays to the end.",
)
describe(
    "Between paragraphs", "Insert a pause before a new paragraph in generated speech."
)
describe(
    "Between points",
    "Pause before a bullet or numbered item that starts on a new line.",
)
describe("Picture", "Crop, replace or animate the selected picture.")
describe("Shape", "Set the fill, position and timing of the selected shape.")
describe("Audio", "Adjust levels, remove noise or edit the selected audio clip.")
describe("Equation", "Change the formula or prepare its spoken explanation.")
describe("Slide", "Add content and choose the current slide’s background.")
describe(
    "Slide preview",
    "Double-click text to edit. Shift-click to select multiple objects.",
)
describe(
    "Timeline layers",
    "Drag clip edges to change timing. Select a layer to see its tools.",
)
describe(
    "Preset|Presets",
    "Choose an arrangement for slides, narration, recording or video editing.",
)

describe(
    "Remove keyframe", "Delete this animation point while retaining other keyframes."
)
describe("Replay", "Play the voice preview again.")
describe(
    "Apply script",
    "Update this slide’s notes. Generate narration to refresh the audio.",
)
describe("Append to script", "Add the reviewed spoken equation to the current notes.")
describe("Apply draft", "Save the edited instructor draft for this slide.")
describe(
    "Course lecture|Research talk|Neuroscience|Engineering",
    "Create a new editable presentation from this starter theme.",
)
describe("Continue", "Apply the current input and go to the next step.")
describe("Test", "Run a local check on the selected component.")
describe(
    "Install", "Install the selected optional component in the application environment."
)


describe(
    "Clear finished",
    "Remove completed jobs from this list and keep their exported files.",
)
describe(
    "Pause after current",
    "Finish the active export and wait before starting the next one.",
)
describe("Cancel export", "Stop rendering the current video.")
describe(
    "Apply voice settings to editor",
    "Use these voice and pause choices when generating narration in this project.",
)
describe("Assign shortcut", "Bind the chosen key combination to the selected command.")
describe("Run", "Run the selected command in the editor.")
describe("Hide", "Hide this window without stopping the current task.")
describe("Browse", "Choose a path using the file picker.")
describe("System health and recovery", "Check memory, delayed responses and export jobs, or reopen an autosaved lecture.")
describe("Projects and backups", "Choose the default projects folder and how often automatic versions are saved.")
describe("Microphone, speakers and camera", "Check the input level, replay a voice sample, test speakers or preview a webcam before recording.")

describe("Shape Fill", "Choose a solid interior color or restore a transparent shape’s fill.")
describe("No Fill", "Show the slide through the shape and keep its outline visible.")
describe("Outline Color", "Choose a border color independent of the shape fill.")
describe("No Outline", "Remove the border from a filled rectangle or ellipse.")
describe("Line Width", "Set the shape outline thickness in slide pixels.")
describe("Ink to LaTeX", "Write a formula or load visible pen strokes, then review the local transcription before inserting it.")
describe("Teaching Mode", "Teach full screen. Record microphone and timed pen strokes, then finish or move to the next slide.")
describe("Ink Replay", "Animate unlocked slide strokes in drawing order from the playhead. Recorded annotations retain their timing.")
describe("Scientific Drawing","Draw axes, functions, waves or vectors. Select a plot and reopen to edit.")
describe("AI Diagram","Draft a process with local Qwen3 VL or enter steps manually. Edit the shapes on the slide.")
describe("Equation Library","Save the selected equation and insert reusable copies across projects.")
describe("Smart Audio","Scan audio for pauses, fillers and repeats. Listen before checking cuts.")

describe("Slide numbers…", "Add, update or remove slide numbers for a range of slides.")
