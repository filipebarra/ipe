# Ipê release history

*The program was called **DicomViewer** up to version 0.99.10. [Back to the README](README.md).
The full history, with every version, is in Portuguese: [CHANGELOG.md](CHANGELOG.md).*

## 0.100.198 (in preparation)

- Red corner button: **Report a problem** (in English it was just “Report”, and a user took it for the study report). The window also says this is not where the study report is written.
- **Enhanced CT/MR with wrong intensities**: the intensity adjustment (Rescale) stored only in the file's shared functional group was ignored — in an Enhanced CT the images showed 1024 HU too high, the file's own window fell outside the image and measurements were wrong. It is now read from the frame, the shared group or the top of the file, in that order (also in flow and in the AIs).
- **Enhanced MR with several phases or dynamics in one file**: each frame's position and time are now read when the series is built (before, only for MPR). The series is in the right order, the phases show up, and the volume of a phase uses that phase — before it mixed them, and "first phase used" could take the last one. Tomosynthesis keeps the file order.
- **Interface watchdog**: if the window freezes for more than 3 seconds, Ipê writes to the log (and to `travamentos.log`) where each part of the program was, and for how long it froze. It goes along with **Report a problem** — a "it froze" now says where it froze.
- **Mammography positioning** (new app for MG, **Position** button; phase 1 of the plan): in the MLO and CC of each side — 2D, synthesized 2D or, without it, tomosynthesis (projection of the central slices) — Ipê finds the pectoral muscle and the nipple by classical detection, draws the PNL and measures: **pectoral down to the PNL level**, **pectoral angle and width**, **10 mm rule** (CC × MLO PNL of the same side), **tissue cut off** at the edges and **possible sagging breast**. Each criterion shows its measurement and rule; the **PGMI grade** of each image and of the study comes from the failures (the rule is shown). Points are corrected with a click and the measurements are redone; **Checked** saves the assessment (start of validation). Shows the technologist and the machine. **It does not go into the report.** Provisional criteria until validation.
- **Sturdier transfers**: (1) a series that fails to download is retried automatically (up to 2 times, after a short wait) — a network drop or a slow PACS no longer loses the series; (2) at the end, Ipê checks that each series arrived with the images the PACS said it had (with C-MOVE, “sent” is not “arrived”); (3) if something is missing, the download ends **in orange, “Incomplete”**, saying which series — before it said “done” and the incomplete study went unnoticed; (4) the **Download what is missing** button asks only for those series; (5) downloading a study again **resumes**: series already complete in the database are not fetched again; (6) when sending, if the connection drops halfway, Ipê reconnects and carries on (up to 3 times) instead of failing every remaining image.
- **Positioning: repeated image** — when the technologist repeated a view, ◀ ▶ on its panel choose which image is evaluated (the one on screen); the study grade, the failures and the 10 mm rule use the chosen one, and **Checked** saves the choice. With no choice, the last one counts.
- **Large image in the breast AI review windows** (density, arterial calcification and positioning): **double-click** an image to open it alone, large, with **zoom**, **pan**, **window** and **magnifier** (wheel, middle button and right button work in any tool); the AI marks can be hidden. In positioning, the points can be **corrected** right there. The density window now shows the four views it used.
- **Positioning: include/exclude from the analysis** — each image has **Included in the analysis**; unchecked, it leaves the study grade and the failures (and will stay out of the technologists' positioning report), but stays measured and on screen, with "excluded from the analysis" in its title.
- **Positioning — new criteria**: on **CC**, **nipple centered** (measured: distance from the nipple to the breast axis, in mm and in % of the half-height of the base at the chest wall; up to 25%, provisional; a dashed line shows the axis), **retroglandular (posterior) fat included** (Yes/No, minor) and **pectoral visible on CC**; on **MLO**, **pectoralis minor visible**. The two pectoral ones are informative: they are recorded and enter the validation, but do not change the PGMI grade. A study measured before needs **Measure again** for the nipple centering.
- **Database by keyboard**: **Enter** opens the selected studies and **Delete** (on the Mac, the delete key) deletes them, with the same confirmation as the toolbar button; while you select studies, the footer shows how many **studies, series and images** are selected.
- **Confirmations by keyboard, everywhere in Ipê**: the button's letter answers (**Y/N** in English, **S/N** in Portuguese and Spanish) and **Yes** is highlighted — **Enter** confirms.
- **AI router**: in Settings ▸ CAD/AI ▸ "What the AIs save and send", the choice **after the result reached the destinations**: keep the study in the database (default), **move it to the trash** or **delete it permanently**. So Ipê receives the study, runs the automatic AIs, sends the result back to the PACS and does not keep the study. It only deletes with **delivery confirmed by each expected destination** (all files accepted), no AI running or queued for the study, no image of it has arrived for 2 minutes and it is not open; a locked study, one with a failed send or with no result sent stays (and the reason goes to the automation history). AIs run by hand delete nothing.
- **Settings ▸ Monitors** in English: the "Paper" column is now "Role".
- **Positioning — phase 2 (validation)**: on each image, the **visual criteria** you mark **Yes/No** — inframammary fold visible and open, pectoral wide and convex (MLO), nipple in profile, no skin folds and no motion blur; unanswered ones stay "to be marked" and do not count in the grade. **Your PGMI grade for the study** (Ipê's by default). **Checked** also saves what Ipê would say alone (points as detected, without the visual criteria) and how far you moved each point, in mm; it **refreshes the window at once** (before you had to close and reopen it); and it adds the **Positioning** finding to the findings panel — which **never goes into the report**. The **Validation** line and the **Validation…** button show the agreement: PGMI grade (simple and weighted κ), each criterion per image, point error (median, p90, within 5 mm; nipple by machine and type) and how many images already have the visual criteria marked. The grade also goes into **AI agreement** and the export dataset.
- **Large image**: a **⊞ Back to the 4 images** button on the left. In **arterial calcification**, the markings can be edited there: **Add** (click at the start and end of each calcification; shown in green), **Delete** (clicking a calcification deletes all of it), **Eraser** (dragging erases just a piece) and **Undo** (Ctrl+Z). Each change redoes the study area, suggestion and scales and is saved; the window says the markings were edited, and areas after editing are estimates. In **positioning**, **Nipple**, **Pectoral — top** and **Pectoral — bottom** are marked (or dragged) on the large image itself, without going back to the 2×2, and the image PGMI grade and criteria show below.
- **Compatibility battery** (for developers): the tests open and draw more than 120 public DICOM files from several vendors and formats (JPEG Lossless, JPEG-LS, JPEG 2000, RLE, big endian, Deflate, Enhanced CT/MR, RT Dose, multiframe…) and import them all into the database at every version. `tools/compat/rodar.py` shows the result as a table and accepts a folder of anonymized studies from other machines.

## 0.100.197 — What changed? in batch, toolbar icons and deleting previous versions

- **What changed? batch** (Lesions menu, or the **Batch…** button in the “What changed?” window): the window lists the patient's studies with their series to tick (ticking one ticks the most similar one in the other studies). Each ticked series is compared with the most similar ticked series of the ticked study just before it (1st × 2nd, 2nd × 3rd…), and optionally also with the oldest study. Everything runs at once and a table shows the summary of each pair; double-click opens the pair side by side.
- **What changed?** with more than one series of the same study: comparing a second series deleted the map and findings of the first. Now each series has its own map (“O que mudou · Ipê · AX FLAIR”) and its own findings.
- **Tiny toolbar icons on Windows and the Mac** (0.100.196): when the » showed up (some button did not fit), it capped the toolbar at 25 px — the icons were very small and Small/Medium/Large changed nothing (it happened when opening a protocol such as breast MRI or PET, which adds buttons to the toolbar). The toolbar is back to the height of the chosen icons, and the buttons a protocol adds get the same size as the others.
- **Delete previous versions** (new checkbox in the new-version notice, remembered): when the new version is installed, deletes what earlier versions left in the program folder (on Windows the installer empties the folder before copying), other copies of Ipê in the usual places (`%LOCALAPPDATA%\Programs\Ipe` and `…\DicomViewer` on Windows; `Ipe.app`/`DicomViewer.app` in Applications on the Mac) and the downloaded packages. A folder is only deleted if it holds nothing but program files; database, studies, settings and AIs stay.

## 0.100.196 — Grouping the AIs again and the toolbar » on Windows

- **Group the AIs under the AI button** again: with each AI on its own button, the AI button (where the option lived) disappeared and there was no way back. The option is now also in the **Applications** menu, in the toolbar right-click menu and in each AI's right-click menu.
- **Toolbar » on Windows** (again): Qt's own overflow button still did not open. The » is now an Ipê button to the right of the toolbar (outside it), shown when a button doesn't fit, opening the menu with the hidden ones.

## 0.100.195 — Findings by AI, deleting an AI's results and a one-column series list

- **English**: the postpone button (new version, AI notice, compression notice) said “Then”; it now says “Later” (and “Más tarde” in Spanish).
- **AI findings**: an **AI** column (which AI each finding came from), a filter by AI besides the status, and a Refresh button. “What changed?” refreshes the window when it finishes.
- **Delete this AI's results (in this study)…** in each AI's menu: removes its findings (including reviewed ones) and the series it saved (SEG, review images, tables, registered prior), after confirmation; the study's original series are not touched.
- **Toolbar (»)**: on Windows, the arrow for the buttons that don't fit opened an empty window; it now opens a menu with each hidden button (and its options).
- **Series list in the viewport corner**: a single scrolling column (with several studies open it used to split into several columns), with **each study's date highlighted** before its series (current study in blue, priors in grey, with the description).

## 0.100.194 — What changed? and patient timeline

- **What changed? (Lesions button arrow ▸ What changed?)**: on the active series, Ipê finds the patient's prior study and the most similar series (warning when slice thickness, plane, field strength or scanner differ), aligns both (rigid; **piecewise** for spine and knee), matches intensity and shows the **change map**: regions that **increased**, **decreased** or are **new**, above the pair's own noise (with an allowance at edges, for the thick slices of 2D studies). The layout becomes current × registered prior, scrolling together; the “What changed” SEG shows the regions in any plane and the window lists each one (double-click goes to it). Everything is saved as reviewable findings.
- **Patient timeline (Lesions button arrow, or right-click in the study list)**: the AI numbers of all the patient's studies in one chart per biomarker, with the change, what changed relevantly (PET ±30%, rising counts, brain volumes ±5%/year, others ±20%) and what is not comparable (different PET tracer or reference). Click a point to open the study; export to Excel.

## 0.100.193 — AIs on the GPU, safer PET across tracers and decimal point

- **AIs on the GPU**: with an NVIDIA card, TotalSegmentator, nnU-Net, autoPET, MedSAM2, TotalSpineSeg and the imported AIs run on the GPU (from minutes to seconds). Settings ▸ System ▸ Performance ▸ **AIs on the GPU** (Automatic, NVIDIA GPU, experimental Apple GPU, CPU only) shows the card found. The segmentation installer installs PyTorch with CUDA when there is a card; if you installed before, run it again to replace only PyTorch. If the GPU fails, the AI runs again on the CPU and the result's version says so.
- **Safer PET tumour burden across tracers**: autoPET (trained on FDG) no longer runs on PSMA, DOTA etc. PET — it says to use the PET tumour burden instead. **¹⁸F-PSMA-1007** is now its own tracer in the PET window, with a fixed SUV 4 threshold (Mittlmeier et al., Front Oncol 2021; adjustable in Settings); a liver at the level of the parotids with no confirmed tracer also uses that threshold, with a warning.
- **Huge foci outside the total**: a soft-tissue focus larger than 300 mL touching bowel, liver, bladder or kidneys (or above 1000 mL with low uptake) — almost always physiological uptake — is left out of the MTV and shows as F1, F2… to be checked. It can be turned off in Settings (bulky disease).
- **References changed**: when the liver or blood pool changes more than twofold from the patient's previous PET, the result warns (different tracer, dose or weight) before the studies are compared.
- **Language**: the external model/imported AI screens and the PET AI results (warnings, locations, types) now come out fully in English or Spanish, also in the exported results spreadsheet.
- **Decimal point in every language**: measurements, AI results, reports, tables, spreadsheets and Ipê Web use the point (1.5 mm, SUV 2.5) in Portuguese and Spanish too; numeric fields accept and show the point. Older results saved with a comma are shown with a point. Large numbers come without a thousands separator or with a space (35 800).

## 0.100.192 — Imported AIs run automatically and confirmed PET tracer

- **Imported AIs run automatically and from the right-click menu**: in the External models window, **Automatic…** makes the model run on its own on every incoming study (on the series of the right modality with the most images; optionally only on series with a term in the description, e.g. STIR), once per study, in the AI queue. In the study list, right-click ▸ AI (on the study or a series) now lists the imported AIs, to run on one or several studies; they are also available in Batch from spreadsheet. Remote models never run on their own.
- **DICOM information** did not open on some GE PET images (“Expected total bytes to be an even multiple…”, private tag (0009,109D)): a private tag with the wrong length no longer breaks the list; it shows as UN and the others show normally.
- **Confirmed PET tracer**: the radiopharmaceutical name is optional in DICOM, and a PSMA study was counted as DOTA. The tumour burden now asks for the tracer before running by hand (like weight, height and glycemia), with the guess and where it came from; it can also be confirmed in the PET… window and is saved on the study. Without confirmation (automatic and batch), the header and the description are checked against the biodistribution on the image (brain, spleen and salivary glands against the liver), and any disagreement shows as **tracer to be checked**. FES and amyloid are now recognized.
- **PET tumour burden**: confluent bone disease (touching from vertebra to vertebra) becomes one focus per bone, instead of a focus of hundreds of mL named after a single bone; counts show without decimals; bone names are translated; the summary title is short (the threshold moved to the details).

## 0.100.191 — Imported AI shows in the viewer

- An imported AI (external model) did not show in the viewer when none of Ipê's own AI tools applied to the study (e.g. breast MRI): the **AI** button stayed hidden. It now appears whenever an external model is turned on, and external models are also in the **Applications** button. The External models window says where to use the model.

## 0.100.190 — Import an AI you trained

- **Import an AI you trained**: Settings ▸ CAD/AI ▸ Import an AI… accepts a trained nnU-Net v2 model (the training folder, the DatasetXXX folder or the ZIP from `nnUNetv2_export_model_to_zip`) or a folder/ZIP in Ipê format. Ipê copies the model, takes the labels from `dataset.json`, writes the manifest and the program that runs nnU-Net in the segmentation environment, and asks you to accept it. The AI appears under AI ▸ External models and saves its result to the study.
- Settings ▸ CAD/AI now has **External models…** (the list, turning on, accepting) and **Import an AI…**.

## 0.100.189 — Philips MR in Enhanced format

- Philips MR (Ingenia, R5.x) in *Enhanced MR* format (one file with all slices): MPR and the AI tools said "The series has no position information (ImagePositionPatient)". Each slice's position and orientation are stored inside the file (Per-Frame Functional Groups) and are now read from there, with slices ordered by position. Applies to brain, prostate, breast and any other series in this format.

## 0.100.188 — Segmentation works again with the new PyTorch

- Segmentation (TotalSegmentator) broken on new installs: PyTorch 2.15/2.16, just released, removed TorchScript from `torch.jit`, and the timm/nnU-Net used by TotalSegmentator still depends on it — error "module 'torch.jit' has no attribute 'interface'" (reported on an M4 Mac, but it affects every system). The installers now stay on PyTorch 2.14 with torchvision 0.29, check PyTorch properly (not just that it imports) and, if the computer's one does not work, replace only it: delete the leftovers, clear the pip cache and install the right pair. They also retry each download. When segmenting, if the problem shows up, the message says what to do instead of the raw error. Studies, database and settings are not touched.

## 0.100.187 — Density on tomosynthesis, CPU and memory limit and spine in stations
- CPU and memory limit: in Settings ▸ System ▸ Performance, **Maximum CPU use** and **Maximum memory use**, 80% by default. AI and heavy processing use at most that share of the cores (on Windows and Linux, pinned to them and below normal priority); if Ipê goes over the memory limit, the AI is stopped with a warning instead of freezing the computer.
- Breast density (NYU network) on tomosynthesis studies: when a view exists only as synthetic 2D (GE V-Preview, C-View), density now uses it, with a warning; before, it was discarded as a tomo slice and the network said "Missing views: R-CC, L-CC". Automatic measurements where the network did not run are redone on their own. Vascular calcification also uses the synthetic 2D where there is no acquired image, in new measurements. The density window warnings follow the program language.
- Spine in stations: when the study has the same sagittal in adjoining stations (cervical, thoracic, lumbar), the "Identify vertebrae and discs" AI stitches them into one series ("Coluna emendada", series 940) and counts from C2 to the sacrum at once.
- Toolbar: when the icons do not fit on screen (common on the Mac), the "»" button at the end of the bar, which opens the remaining ones, is now visible (it was invisible in the dark theme).
- macOS: the red "Report" button now shows at the right of the status bar (the system menu bar does not show the window corner, so the button was missing). Help ▸ Report a problem is still in the menu.

## 0.100.186 — AI progress in the program language and spinal cord on Windows
- Spinal cord and canal (TotalSpineSeg) on Windows: no longer fails with "cannot find context for 'forkserver'".
- The AI progress window (e.g., "Counting from C2 on the other series — vertebrae…", "on CPU it takes a few minutes") now follows the program language.
- Text already in the program language is not translated again (in English, "a few minutes" became "to few minutes").

## 0.100.185 — AI results in the program language
- The "ready" messages, the warnings ("Check: …"), the report sentences and the OT tables of every AI now come out in the program language (they were in Portuguese even with Ipê in English or Spanish). In English, decimals use a point (10.4 %), also in the measurements column of AI findings.
- OT tables: the "s⁻¹" the font could not draw (a small box appeared) now shows as "s-1".
- Tables made on the central server follow the server language.

## 0.100.184 — Angio by vessel and a note on tools not yet validated
- **Angio by vessel** (**Vessels** button, CT angiography): a vessel list and, for the chosen one, the **axial** with the vessel names, **cross-sections** perpendicular to the centerline and the straightened **curved MPR**, all linked. The AI (TotalSegmentator, open task) traces the aorta, brachiocephalic trunk, common carotids, subclavians, iliacs and large veins and puts the largest diameter in AI findings; the **coronaries** and any vessel are added as a **manually drawn path**.
- On each cross-section: measured contrast-filled lumen (maximum, minimum and area-derived diameters, area, HU) with the outline drawn; **stenosis** by diameter and by area against a reference segment; **go to the narrowest**. No FFR and no plaque composition.
- A small **"Not yet validated"** note (in the button tooltip, the ready message and the window) on the AIs and tools not yet validated by the author: vascular calcifications, body composition and bone density, nodules, Genant, liver lesions, aorta, vessels, coronary calcium, tumor burden, autoPET, BraTS, FLAMeS, spinal cord, SynthSR, prostate, PI-CAI, skull indices, box segmentation (MedSAM2), cephalometry and elastography stiffness.
- Fixes to 0.100.183: the endoscopy autopilot no longer leaves through the volume border; the per-class count of the annotation panel updates immediately; runtime-built texts (perfusion, flow, ECG, stitching, annotation import) are translated.

## 0.100.183 — Viewport video, series stitching, perfusion, flow, ECG, DTI with tractography, virtual endoscopy and annotation for AI
- **Record video of the viewport** (scroll menu): slices, phases or one 3D turn, as MP4 or PNG, or live while you work. In fusion/3D, a video of the spin.
- **Stitch series**: MR/CT stations (whole spine, whole body) by position in space, with brightness matched; radiographs in parts by the overlapping region, with editable junctions. Saved as a new series.
- **Hanging protocols as files**: export and import (`.ipeprot.json`), mammography ones too, without deleting yours.
- **Brain perfusion** (CT and DSC MR): automatic AIF and VOF, CBF, CBV, MTT, Tmax and TTP by SVD (oSVD by default), saved as color series.
- **Remove bone** in CT angiography 3D.
- **Annotate to train AI**: class tree with color and label; new ROIs get the class; tree and contours as JSON; the AI export uses the classes as labels.
- **Phase-contrast flow**: velocity and flow rate over the cycle, volumes, regurgitant fraction and output in an ROI, with VENC from the header and background correction.
- **DICOM ECG** opens in the viewport on grid paper (12 leads and rhythm); speed, gain, filter and heart rate.
- **DTI**: FA, MD and color FA; tractography from an ROI or the whole brain, in 3D and over the images; saved series and TrackVis export (.trk).
- **Virtual endoscopy**: camera inside the colon, the airways or a vessel, from the 3D cursor, with an autopilot that follows the lumen; the 2D viewports follow.
- **Mammography**: a Settings checkbox for whether a series placed by hand brings the whole view. **Ipê Web**: a Central checkbox to allow "Keep me signed in".
- Translations: nipple distance, dynamic panel, map and mammography labels and the ADC panel.

## 0.100.182 — Breast MRI: chosen lesion on the curve and the map, lesion window that stays, collapsible panels; mammography by view
- **Lesion on the dynamic study**: the window stays on top of the study while you mark the nipple and only goes away when you close it; closed without saving, it asks (**Save as measurement**, **Discard**, **Keep editing**).
- **Select measure** picks the segmented lesion by clicking inside it, on any slice and viewport, the map included. In the dynamic panel, **Lesions: All / Selected only / None** applies to the curve and the map; **ROIs and points** turns the ROI curves on and off; the **curve under the cursor** works in any viewport.
- The **dynamic panel** and the **thumbnail strip** collapse to the edge, like the database panels.
- **Fibroglandular**: texts translated, and the map appears at once, without reopening the study. Lesion parameters and results translated too.
- **Mammography**: the series name in the viewport and in the series menu shows the view (R CC, L MLO…); a series placed by hand (dragged from the strip or clicked) brings the whole view on the mouse wheel — repeats, extra views, synthetic 2D and tomosynthesis — as in the display protocol.

## 0.100.181 — Signed Windows installer, lossless compression by default, Hide on every exam
- **Signed Windows build**: the installer, the uninstaller and Ipe.exe carry an Authenticode signature from the **Open Source Developer Filipe Ramos Barra** certificate (Certum), with a timestamp. Windows shows the publisher instead of "unknown publisher".
- **Automatic compression on by default**: studies are compressed losslessly (JPEG-LS, checked pixel by pixel) a few minutes after arrival. On first launch, a notice explains it and shows where to change or turn it off (Settings ▸ Database ▸ Archive compression), with a red **Got it, don't show again** button. The "AI not installed" notice got the same button.
- **Hide** (home screen) now also applies to studies opened afterwards: the tab and the images come without the patient's name (before, only in meeting mode).

## 0.100.180 — Lists and live meeting in Ipê Web and desktop Ipê, AI that learns from rejections, protocol bar
- **Case lists in Ipê Web** (*Case lists…* button): folders and lists, the cases of each, create a list, remove a case; in the viewer, right-click ▸ *Add to case list*. **Meeting mode** in the browser: the cases as cards and, in each case, the ◀ ▶, Cases, History and Reveal answer bar.
- **Live meeting**, led from **Ipê Web** or **desktop Ipê** (right-click the list ▸ *Live meeting*), with the participants in the browser. **Everyone follows me** (you open a case or go back to the cases and everyone goes along, same slice, window and zoom) or **Free mode** (each one opens any case). **Anonymized**: name and ID become the case name and dates, birth date, accession, institution and physicians are hidden; a guest without a login sees only the cases of the list, cannot download the DICOM or open attachments. Desktop and Web meetings don't mix: one live meeting per user at a time.
- **Export to train AI follows your review**: a confirmed or corrected AI finding becomes a label; a rejected one becomes a negative example (`negativos/`, `annotations_descartadas.json`); unreviewed suggestions are left out. New `revisao_ia.json` (state, reviewer, model and version of each mask) and `classificacoes.csv` (density and vascular calcification: AI × radiologist).
- **AI agreement** (Reports ▸ *AI agreement* and a button in CAD/AI): acceptance and rejection per AI, by type, reviewer and version; density and vascular calcification with agreement and kappa; CSV.
- **Display protocol bar on every exam**: the protocol name switches protocols; with no protocol, the bar lets you choose one or build a new one's steps from the screen, with name and rule suggested by the exam (repeats on matching exams).

## 0.100.179 — Export to train AI and external AI models
- **Export to train AI** (Export ▸ *To train AI*): volumes (CT, MR, PET) go out in the **nnU-Net** layout (NIfTI images and label maps, with `dataset.json`) and 2D images (mammography, X-ray, US) in **COCO** (polygons, masks and one label PNG per image). Segmentations and ROIs become masks; rulers, angles, arrows, texts and orthopedic points go to `medidas.json`, in pixel/voxel and mm. No identification in the files; redaction masks are applied; name and ID only in `casos.csv` if asked.
- **External AI models**: open the result of a model run elsewhere (NIfTI/PNG mask and JSON findings), register a local or Docker model (no network) through a manifest, or use a model on an HTTPS server (only NIfTI/PNG go, without name, ID, dates or UIDs). The result becomes SEG and SR in the exam — in CAD/AI, 3D and Ipê Web. Everything is off by default: the administrator turns it on, registers and accepts each model (Settings ▸ CAD/AI ▸ External models), with a warning before each remote sending and an access log entry. The contract is in the guide and there is an example model.
- **Ipê Web**: external models accepted on the server appear in the AI tab and run on the server.

## 0.100.178 — Dentistry and live sharing in Ipê Web, orthopedics, mask, marks on the bar, presentation
- **Share live (Ipê Web):** right-click on the image ▸ *Share live*. Guests follow your screen — layout, series, slice, zoom, window, laser and measurements — each loading the images from the server (not video). Invitation for people with a login and a view-only guest link (4 hours, revoked on closing). A guest can go free or follow and ask for the floor; the person who opened it hands over the floor and takes it back. Everything in the access log.
- **Dentistry in Ipê Web:** right-click on a CT/CBCT ▸ *Dentistry*. Arch (drawn or detected), panoramic and cross-sections, manual and 1-click canal, implants from the library, FDI, automatic occlusal plane, structures at risk, bone height, airway, sinus, cyst, TMJ and metal artifact reduction. The calculations are desktop Ipê's, on the server; the plan is the same in both.
- **Orthopedics** (Measurements menu ▸ Orthopedics, desktop and web): TT-TG (the TT may be on another slice), lower limb axes (HKA, MAD, mLDFA, mMPTA, JLCA), Miniaci high tibial osteotomy, foot arch (Costa-Bartani, calcaneal pitch, height) and sagittal balance (SVA, PI, PT, SS), with guided points.
- **Mask**: hides text burned into the image; in the anonymized output (export, case package and case list) the pixels are erased.
- **Marks on the position bar**: key image, measurement and AI; ▲▼ or Alt+, / Alt+. jump from one to the next.
- **Presentation**: laser (L), fading stroke (Shift+L) and fading arrow, with selectable color.
- **Propagate the ROI** to the other viewports: the copies follow when the source changes.
- **Configurable toolbar** by right-click (icon size; show/hide) and a **skipped slices warning** that can be turned off.
- **Fixed (Ipê Web):** with two or more viewports, the right-click menu did not find the measurement under the mouse; on a study link, a request could reach the server with the data of the previous request.

## 0.100.177 — Report button on by default, signed releases, notarized macOS
- **Red "Report" button on by default:** reports go to the "Relatos do Ipê" form with no setup.
- **Signed releases:** every version ships with a signed checksum list (`SHA256SUMS.txt.sig` and `.asc`) and GitHub build provenance. The Ipê updater checks the signature before downloading and refuses a new version that is unsigned or whose signature does not match. Public key on the site (Download page).
- **macOS signed and notarized by Apple** (Developer ID): Ipê opens on a Mac without the "unidentified developer" warning.

## 0.100.176 — Default shortcuts, red Report button, uninstaller that asks, stiffness in both acquisitions
- **Default shortcuts:** the most used actions now come with a key, by the letter of the English name (W = Window, Z = Zoom, P = Pan, S = Stack…), the OsiriX/Horos map. Keys you already chose are kept.
- **Red "Report" button** in the menu bar: error or suggestion, sent to a Google Form with the end of the log (patient names removed, viewable and editable); access test; without access, saved to a file.
- **Uninstaller asks** (Windows and Linux), everything unmarked, whether to delete the database, the settings and the installed AIs.
- **MR elastography:** both acquisitions (Standard and Short T2*) with all their numbers, side by side.

## 0.100.175 — Dentistry: metal artifact reduction and intraoral scan
- **Reduce the metal artifact**: normalized MAR (NMAR) by reprojecting the reconstructed volume, saved as a **new series "MAR do Ipê (NMAR)"**; the original never changes. On a phantom it removed about half of moderate streaks; far less than the scanner's own MAR.
- **Overlay the intraoral scan (STL)**: rigid ICP fit to the CBCT teeth (several starts, trimmed), shown on slices and in 3D, with RMS error and the share of points within 0.5 mm; included in the 3D plan export.
- FDI numbering and occlusal plane no longer break with a metal crown or implant (metal left out of the crown threshold).
- Website: new **Dental CBCT** task and home-page highlight, with five clips in EN/PT/ES recorded on a synthetic CBCT.

## 0.100.174 — Dentistry: implant library, automatic occlusal plane and FDI numbering
- **Implant library**: brand → line → diameter → length, 27 factory lines; lines checked against the manufacturer catalog name their source, the others say "sizes to check in the catalog". The practice can **add its own lines**. The placed implant keeps brand and line.
- **Automatic occlusal plane**: finds the crowns along the arch and fits the plane between upper and lower cusps; applies pitch and roll to the arch.
- **Number the teeth (FDI)**: give one tooth number and click it on the panoramic; the others are numbered in FDI order, skipping missing teeth by the size of the gap.

## 0.100.173 — Dentistry: TMJ measurements, sinus cysts, synthetic panoramic and lateral ceph
- **TMJ measurements**: on the cut perpendicular to the condyle, click the middle of the condylar head: **anterior, superior and posterior joint spaces** (Ikeda method) and the condyle **anteroposterior width**, drawn on the cut; with both sides measured, the text includes the **R − L difference**.
- **Sinus cyst**: click inside the lesion; it becomes the structure "Sinus cyst N" with **volume and three diameters**.
- **Synthetic panoramic**: imitates the panoramic radiograph by summing the arch focal trough (20 mm); saved in the study and opened in a free frame.
- **Synthetic lateral ceph**: lateral projection of the volume, face to the right, superior up, square pixels with the pixel size saved; parallel projection, without the ~10% magnification of a conventional cephalogram.

## 0.100.172 — Dentistry: plan in 3D, airway color map and exports
- **See the plan in 3D** (tooth menu): opens the series 3D in a free frame with the **mandibular canal** (yellow), the **implants** colored by distance to the canal (green ≥ 2 mm, orange < 2 mm, red invades) and the **risk structures** (lilac). It also works in any 3D of the series: 3D menu ▸ Segmented structures.
- **Airway color map**: when measuring the airway, each slice's area becomes a continuous color from **red (narrowest) to blue (widest)**, on the slices and in 3D; the legend goes into the result copied to the report.
- **Export the view**: panoramic and current cross-section as on screen, plus a **sheet of cross-sections** around the current one, as PNG, JPEG or **saved in the study** (DICOM).
- **Export the plan in 3D**: bone (by the study's own threshold) + canals, implants and risks, in patient millimeters, as **STL**, **3MF**, OBJ, PLY or GLB, with smooth closed meshes.
- Fix: measuring the airway (or the sinus) twice in a row raised an error in the Structures panel.

## 0.100.171 — Report dictation (Whisper, offline, no graphics card)
- **Dictate button** in the report window (or **F9**): speak and click again (or F9) to stop; the text goes in **where the cursor was**, with spacing and capitalization fixed. **Esc** cancels. One Ctrl+Z undoes the dictated passage.
- Runs **on this computer, on the CPU**, with **faster-whisper** (int8): the audio never leaves the computer and no internet is needed after installation. The model loads while you speak, so transcription starts as soon as you stop.
- **Two models**, chosen with the button arrow: **small** (default, ~460 MB, for any computer) and **large-v3-turbo** (~1.6 GB, better with technical terms, slower on the CPU).
- **Exam vocabulary** goes in as Whisper's initial prompt (BI-RADS, spiculated, PI-RADS, non-mass enhancement…, per mammography, breast MRI, prostate MRI, US, CT, MRI, PET), together with the text just before the cursor: it helps with acronyms and terms.
- **Installed separately**, once: Settings ▸ CAD/AI ▸ **Install report dictation**, or from the Dictate button arrow. It creates an environment just for dictation (~300 MB, no PyTorch) and downloads the model. On Linux the microphone needs PortAudio (`sudo apt install libportaudio2`).
- Desktop Ipê for now; Ipê Web comes next (the browser records and the server transcribes).

## 0.100.170 — Dentistry: airway, sinuses, TMJ, bone height and risk structures
- **Airway** (tooth menu ▸ Airways and sinuses): click inside the airway on the axial slice; Ipê segments the cavity (the threshold comes from the scan itself, since CBCT has no calibrated HU) and measures **volume, minimum area (and its slice) and mean area**, creating in the Structures panel the airway and a **red narrow zone** (slices within 25 % of the minimum). The analyzed length is adjustable (default 80 mm). It warns if the segmentation leaks.
- **Maxillary sinus**: click on the sinus air; it computes air volume, **mucosal thickening / opacification** (soft tissue inside the bony walls), the percentage of the sinus and the estimated maximum thickness. Air and mucosa become two editable structures.
- **Residual bone height**: click on the ridge crest; it measures vertically up to the sinus air (mean of 5 columns) and draws the measure on the panoramic and the cross-section.
- **TMJ**: a tool that draws a line on the axial along the condyle and opens cross-sections **perpendicular to it** (scroll from the medial to the lateral pole); it says right or left.
- **Implant risk structures**: mark the mental foramen, anterior loop, incisive canal and sinus floor. The implant now warns about the distance to the tightest one (margins 2 / 3 / 1.5 / 1 mm), with the same alert colors as the canal. They are saved with the arch.
- **CBCT has no calibrated HU**: a warning (once per series) when opening the arch or measuring; results copied for the report carry the note.
- Implant: **Common sizes** menu (Ø3.5 to 6 × 8 to 11.5 mm). **Copy the last result for the report** button.
- Validated with synthetic volumes; still to be checked on real CBCT (sinus and airway depend a lot on the device).

## 0.100.169 — Firmer automatic mandibular canal, now correctable
- **The click now snaps to the nearest canal** (up to 4 mm): on the panoramic the click rarely lands exactly inside the canal.
- **It only follows inside bone** (air and soft tissue are dark too and pulled the trace to the bone edge); CBCT noise is smoothed first.
- **It stops where the canal ends** (mental foramen, incisive canal): the trace is cut when the tube stops being darker than bone for more than ~5 mm.
- If no canal is found near the click, it says so and suggests clicking on a cross-section or using the manual canal.
- **New "Canal: correct" tool** (tooth menu): drag the yellow circle on the cross-section (or the line on the panoramic) and the nearby stretch follows, with the effect falling off over ~4 mm. Scroll and drag again where needed.

## 0.100.168 — Arch: move the points after it is generated
- The arch points (hand-drawn or auto-detected) show on the axial slice. With the **"Arch: move points"** tool (tooth menu; selected automatically after auto-detection): **drag** a point and the panoramic and cross-sections are rebuilt; **click the line** to add a point; **double-click** a point to remove it (minimum 3).
- Canals, implants, tilt and panoramic size stay as they were.

## 0.100.167 — Dentistry, step 3: tooth button, 1-click canal, virtual implant
- **Tooth button on the toolbar** (shown on face/CBCT exams): all dental functions in one menu. They **left the 3D menu**.
- **Mandibular canal in 1 click:** click inside the canal (on the panoramic or a cross-section) and Ipê traces it both ways, up to the midline. The manual canal (by points) remains. D/R layers to show, hide and delete; **tube** with adjustable diameter, drawn on the panoramic and cross-sections.
- **Virtual implant:** click on the cross-section (vertical) or drag to tilt. Diameter and length in the menu. Shows the **live distance to the canal wall**: green (≥ 2 mm), orange (< 2 mm), red (invades). Appears on cross-sections and panoramic; saved with the arch.
- **Arch: detect automatically** on the active axial slice (pick a slice at tooth level). **Panoramic: adjustable height and range**.
- **Go to tooth (FDI):** type 36, 11… and the cross-sections jump to it.
- **Dental window presets:** bone, whole tooth, enamel, soft tissue, sinus/airway.
- Tested on synthetic volumes only; always verify on the CBCT.

## 0.100.166 — Fix: mandibular canal was not shown on the panoramic
- The canal points, the finished canal, the cross-section line on the panoramic and the "Canal R/L" circles on the cross-sections **were not drawn** (the panoramic has no 3D position and drawing was skipped). They now show.

## 0.100.165 — Dentistry, step 2: mandibular canal, panoramic marker and saved arch
- **Marker on the panoramic:** an orange line shows where the cross-section you are viewing sits.
- **"Canal" tool** (3D/MPR menu): click the mandibular canal points on the panoramic; double-click to finish. The side (R/L) is recognised automatically. On the cross-sections a **yellow circle "Canal R/L"** shows where the canal runs; scroll to follow it. Measure the distance to the crest with the ruler.
- The canal **stays marked** when you reorient the arch.
- **The arch is saved in the database** (points, tilt and canals) and reopens with "Dental arch: open the saved one".

## 0.100.164 — Dentistry, step 1: dental arch, panoramic and cross-sections
- **"Arch" tool** (3D/MPR menu): click the arch points on an axial slice (from one molar to the other; double-click to finish). Ipê opens the **panoramic** and the **cross-sections** beside it.
- **Panoramic:** scrolling moves the sheet buccally/lingually (±20 mm); thickness and MIP/MinIP/average from the "Esp" button.
- **Cross-sections:** one every 1 mm, perpendicular to the arch. **Slice 0 = midline**; **patient's right is negative**, left positive (as in i-CAT). The axial view shows where the slice is.
- **Arch orientation…** (same menu): tilts the vertical (front–back and right–left) until it is perpendicular to the occlusal plane; the panoramic and cross-sections follow, without resampling the volume.
- **"Tooth" tool**: click the tooth on the panoramic; Ipê **suggests the FDI number** (11–48, deciduous 51–85) from the position and you confirm or change it.
- **Report template "Cone-beam CT (CBCT) — dental"** (teeth, alveolar bone, canal, sinuses, TMJ, airway).

## 0.100.163 — Slice thickness in any viewport (click "Esp")
- In the bottom-left corner, **"Esp 0.3 mm ▾"** is now a button: it opens the **thickness** (thin, 1, 2, 3, 5, 8, 10, 15, 20, 30, 40 mm) and **how to combine** the slices (**Average, MIP, MinIP**).
- Works for **any plane and series**: plain stacks (combines neighbouring slices), straight and oblique MPR, and now also **curved MPR** (sheets parallel to the curved cut). The label shows the thickness and mode.
- The MPR thickness bar stays; the corner button does the same in any viewport.

## 0.100.162 — Ipê Web: large series (PET/CT) open in MPR instead of a memory error
- Series over 1.5 GB (computed at 4 bytes per pixel) were refused when reformatting (MPR/MIP). They now load with **1 slice in every 2, 3 or 4** (just enough to fit), with an on-screen notice. The MPR is a little coarser along the slice direction; the normal stack keeps every slice.
- Beyond 1 in 4 it still refuses, with the previous message.

## 0.100.161 — Exams downloaded from the server show up in the local database
- When **copying/moving from the server to this computer**, the exam went into the local database owned by the **server** username. If your local login had a different name, the database filter **hid** it. Now, if the local database has users and none with that name, the exam is stored as **shared** there and shows for every login on that computer.
- Exams downloaded earlier: the administrator can see them by choosing the "User: <server name>" database and move them to shared.

## 0.100.160 — Name of the protocol in use, and 3D views in English
- **"Save the screen as a step" opens on the protocol in use** (on a PET/CT it opened on "CT of chest"), and the **protocol bar shows its name prominently** ("Protocol: PET/CT").
- **English:** the 3D views are now *Anterior / Posterior / Superior / Inferior* (they read "Prior" and "Upper/Lower"). "Prior" is kept only for the prior exam; the density-review button now reads "Previous".

## 0.100.159 — Default PET/CT protocol with step 1 "CT and PET"
- The factory PET/CT protocol now has, as **step 1, "CT e PET"**: the CT and the (corrected) PET in coronal view, side by side and without fusion, with the PET in the hot colour table — exactly as Filipe built it. The other steps stay as they were.
- Those who already have the PET/CT protocol get the step in front, once (if they do not already have one with that name); the "TC e PET separados (escolher as fusões)" step from 0.100.156 is replaced by this one, without duplicating.

## 0.100.158 — PET/CT fuses on its own, but with the series you choose
- **When the protocol opens a PET/CT, the program asks for the fusion pairs** (CT ↔ PET), suggesting the largest CT and the corrected PET; you confirm or change them, and can add rows. After that the protocol **fuses automatically** with the chosen pair, in every step. The program does not pick the fusion series by itself. (Fixes 0.100.157, which left the steps without fusion.)
- With more than one pair, the protocol steps use the **first** one; to see all of them side by side use **Fusion ▸ Choose several fusions…**. Cancelling the question opens the steps without fusion.
- Choices made later (corner menu ▸ **Fuse with…**) apply to the following steps.

## 0.100.157 — Fusion by chosen pairs and scrolling that leaves the other planes alone
- **Scrolling one plane does not move the others**: scrolling the axial only changes the axial; coronal and sagittal stay as they are (before, their centre moved with every slice). Only parallel planes move together when scrolling; taking the other planes to a point is still the job of the 3D cursor (Shift).
- **No automatic fusion**: the PET/CT protocol steps no longer fuse on their own. Each pane uses the **pair you chose** (CT ↔ PET), through the pane's corner menu (**Fuse with…**) or **Fusion ▸ Choose several fusions…**. With no choice the pane opens without fusion and the bottom bar says where to choose.
- **Choose several fusions as pairs**: the window now has one row per fusion, with each one's base series and overlay series (for example, whole-body CT + PET AC, and lung CT + PET AC). **＋ Another fusion** adds rows, **Remove** deletes one. The chosen pair also applies to the other steps of the protocol.

## 0.100.156 — PET/CT: fast step changes, correct sync and fusions of your choice
- **Step changes no longer rebuild the CT**: the program kept only the last volume in memory and rebuilt the whole CT at every step. It now keeps the recent volumes while they fit in the memory limit (Preferences ▸ Performance), so going back and forth between steps is immediate.
- **Correct sync (Shift + mouse and scrolling) on PET/CT**: when linking the protocol's panes, the program stored the difference of where each one happened to be (the middle of the CT and the middle of the PET are not the same place), so the sync came out crooked. CT and PET of the same exam now always go to the **same patient point**. A series that does not cover the point (chest CT with the cursor in the abdomen) stays where it is instead of jumping to the end slice. Manual sync mode still keeps the offset you left.
- **Pick the fusion series in the pane itself**: the pane's corner menu (the same one used to change the series) has **Fuse with…** — choose the PET (or another series) overlaid on that pane, or **No fusion**.
- **Pick several fusions**: in **Fusion ▸ Choose several fusions (CTs × PETs)…** (and in the corner menu) tick the CTs (whole body, neuro, lung…) and the PETs; each combination becomes a pane, all moving together.
- **New 1st step of the PET/CT protocol: "CT and PET separate (choose the fusions)"**: opens the CT and the PET side by side with no automatic fusion, so you choose what to fuse. Those who already have the PET/CT protocol get the step in front, once, without touching their own.

## 0.100.155 — PET/CT opens without freezing on an 8 GB PC
- **Lighter CT volume**: the volume is now built straight in 16 bits (it used to go through a 32-bit temporary, twice the memory) and **without filling the image cache** with the slices — peak memory drops a lot. Slices are decoded in parallel, and JPEG 2000 now uses a decoder that uses every core (a JPEG 2000 CT builds about 2× faster on 2 cores, more with 4 or more).
- **No more freeze when the protocol opens a PET/CT**: while building, "Building the 3D volume… n/total" shows in the bottom bar and the window keeps repainting. The PET volume the MPR already built is reused by the fusion (no second build).
- **Rotating MIP without the load**: each angle of the automatic rotation is drawn once and kept; from the second turn on, rotating costs no CPU. The interval between frames follows the drawing time, so on a weak PC the rotation slows down instead of locking the screen.

## 0.100.154 — Slimmer bottom bar and server warning when publishing cases
- **Bottom bar**: the network signal sits on the left, the user in the middle and, on the right, just an **ⓘ**. Hovering it raises a stacked list with the DICOM node, server, printer, API, memory, image cache and the not-for-diagnostic-use notice. The AI task badge and the Windows administrator warning stay on the bar. Passing messages (such as "Preferences saved.") replace the signal for a few seconds.
- **Case package ▸ Publish on this server**: without the central server on this computer, the line turns red with a warning, and a **Turn on this computer's central server** button switches it on right there (asks for confirmation and the configure permission). To change it later: Settings ▸ Network ▸ Central server. Clients of another server see a note that publishing is done on the server computer.

## 0.100.153 — Grayscale ultrasound stored as colour now takes windowing and colour tables
- Fixed: ultrasound that the scanner stores as RGB/YBR (like Samsung's) but that is only grayscale B-mode was treated as a colour image, so you could not change the window, invert it or apply colour tables. It now opens as a single-channel image, like other ultrasound. Frames with Doppler or any real colour (more than 0.1% of the pixels) stay in colour.

## 0.100.152 — Colour ultrasound in JPEG is no longer green and magenta
- Fixed: colour images (e.g. Samsung ultrasound, lossy JPEG, YBR colour) showed a green background and magenta tissue, because the colour was converted from YBR to RGB twice — the decoder already returns RGB. Applies to any YBR colour exam (JPEG, JPEG 2000, JPEG-LS, RLE or uncompressed).

## 0.100.151 — Archive compression in Settings: on arrival, per modality, HTJ2K
- Automatic compression moved out of the Archive report into **Settings ▸ Database ▸ Archive compression…** (the report remains under File).
- **When**: *as soon as the exam arrives* (the pass runs every 5 minutes and waits 2 minutes for reception) or *after N days* in the system (pass every 6 hours).
- **Modalities**: all, or only the ticked ones (CT, MR, MG, DX, CR, US, PT, NM, XA, RF and any present in the database).
- **Format**: besides JPEG-LS, JPEG 2000 and RLE, now **lossless HTJ2K** (the same as the network and cases). Everything stays lossless, checked pixel by pixel before swapping, with the same SOP Instance UID.

## 0.100.150 — PET window on the fusion line
- The zone that windows only the PET is now the **Fusion: PET Se … 55%  0.0–8.0 SUV** line itself (pane's lower-left corner), no longer a separate line on the right. Click and drag on it; a click without dragging opens the SUV presets.

## 0.100.149 — PET/CT: separate fusion window and reading protocol
- **PET window separate from CT**: with fusion on, the pane's lower-right corner gets a second zone with the overlay window (e.g. `PET Se 12  0.0–8.0 SUV`). **Click and drag** on it to window only the PET (← → width, ↑ ↓ level); the CT zone still windows only the CT; **click without dragging** opens the presets (SUV 0–3, 0–5, 0–8, 0–10, 0–15, 0–20).
- **PET/CT reading protocol** (built in, editable in Preferences ▸ Display protocols), with four steps: *Reading* (CT+PET fused axial and coronal, PET in SUV 0–8 and a rotating inverted 3D MIP), *Coronal, sagittal and axial* fused, *PET without correction (NAC)* beside the corrected one and *With the previous exam* (fusion and MIP, current and previous side by side). PET/CT uses the PET protocol before the CT one.
- Protocol panes gained **Fusion on top** (series, window, colour and opacity) and the `mod:PT` / `mod:CT` pattern to pick the series by modality (the one with the most slices — the scout does not replace the CT). A PET window in a pane accepts SUV: `suv:0/8`.

## 0.100.148 — Cases: maximum compression with minimal loss; fusion and 3D rotation as ready-made series
- **Every case package now uses the highest compression that keeps the loss minimal**: grayscale images go as near-lossless HTJ2K (maximum error of 1–2 levels in 1000 for CT, MR and mammography, even less for PET and nuclear medicine; checked on the way back, and if the check fails the image goes lossless) and colour images as lossless HTJ2K. In the samples the package got 3–16× smaller and opens much faster.
- **Fusion and 3D rotation ready for the case**: **Fusion ▸ Save the active pane's fusion as a series (for cases)…** composes the base with the overlay (e.g. PET on CT) slice by slice into an ordinary series; **Save the active pane's 3D rotation as a series…** records a 360° turn (36 images) of the 3D. Both go into the package like any series, and the browser only shows ready images — no volume fusion, no running out of memory.

## 0.100.147 — Published cases: delete from Database settings; translated texts
- **Settings ▸ Database ▸ Manage published cases (view and delete)…**: lists the packs online on this server; **Delete (take offline)** removes the address and the published files (the case list and the Ipê studies stay). Stopping the server deletes nothing: when it starts again the cases are back online.
- Missing English and Spanish translations: the SUV sphere label on the image and the case-pack messages.

## 0.100.146 — SUV sphere; case packages on the network and published on the server
- **SUV sphere** (PET tool, in the measurement menu and under Fusion): click on the lesion and Ipê measures a 3D sphere around the point — **SUVmax, SUVmean, SUVpeak** (highest 1 cm³ mean), volume in mL and TLG — and leaves the circle with the numbers on the image (the measurement is saved with the study). Adjustable radius (default 10 mm) under **Fusion ▸ SUV sphere: choose the radius…**.
- **Case package on the network**: when exporting the list, the option **Let anyone on the same network open the cases** makes "Abrir casos" (the package's `ipe.exe`) serve the intranet; the window shows the address to give to whoever will view, no Ipê username and password. Open access or a **keyword** (stored only as a hash; 5 wrong tries lock out for 10 minutes).
- **Publish on the server**: **Publish on this server, at the same address as Ipê Web, in an extra folder** (e.g. `http://server/casosmama/`), also open or with a keyword. Someone with only the keyword reaches just the cases, never the rest of the server. List, copy address, change keyword and take offline under **Settings ▸ Network ▸ Cases published on this server…**.
- *Not resolved*: the breast density that did not run with Ipê in Portuguese is still under investigation (not reproduced here; the error message is missing).

## 0.100.145 — Study list: Home, End, PgUp and PgDn
In the study list, **Home** goes to the first study and **End** to the last; **PgUp** and **PgDn** move one page. With **Shift**, the selection extends there. Before, with the whole row selected, these keys only moved the column.

## 0.100.144 — Deleting a series or image no longer freezes; Cleanup under Settings ▸ Database
- **Delete series, delete image** (right-click), **Clean now**, **empty** and **restore from the trash** ran on the screen itself, and on a client each step goes over the network: Ipê froze until done. They now run in the background, with a progress bar that does not block the window. One operation at a time.
- **Database cleanup** moves to **Settings ▸ Database ▸ Database cleanup (policy and trash)…** (it opens on the Cleanup tab). Settings ▸ Network ▸ Automation stays, without the word cleanup.

## 0.100.143 — Coronary calcium: liver noise only near the liver; catheter and series edge leave the score
- **Liver-dome diffuse noise** now counts only within 15 mm of the liver or stomach (mean < 175 HU, up to 20% of pixels ≥ 220 HU, ≥ 20 mm² in a slice) → **RU**. (Without the proximity condition, the 0.100.142 rule removed real weak plaque at the tip of the LAD and in the LCx.)
- **Catheter**: a thin, dense (mean ≥ 600 HU) tube continuous over ≥ 6 slices → new **MT** segment, outside the score. The venae cavae join **FE**: in one exam the tip of an infusion catheter in the cava counted 474 in the RCA.
- **Series edge**: a lesion only in the first or last slice with mean < 200 HU → **RU** (the last slice, at the diaphragm, is the noisiest; in one exam it counted 275 in the LCx).

## 0.100.142 — Coronary calcium: liver, oesophagus and diffuse noise leave the score; proximal LAD no longer goes to the LCx
- Against 90 calcium-score reports, Ipê found calcium in 26 of 63 exams reported as 0, mostly in the LCx: liver-dome noise under the heart and dense oesophageal content behind the left atrium.
- TotalSegmentator now also finds **liver, stomach and oesophagus**; lesions inside them go to the new **FE** segment, outside the score.
- **Diffuse noise** (mean < 180 HU, < 10% of pixels ≥ 220 HU, ≥ 10 mm² in a slice) goes to **RU**.
- **LAD vs LCx at the base**: up to 35 mm below the aortic root and to its left, anterior to the root is LAD, posterior is LCx.

## 0.100.141 — PACS: a selected series counts as a request for that series only
- In the PACS window, **selecting a series row** (without ticking it) or **double-clicking it** downloaded the **whole study**. Now it means only that series. With ✔ on one or more series, the ticked ones count. Applies to download, sending to another destination and send.
- To check: the download in the list shows "(1 series)" in its name when only one was requested.

## 0.100.140 — PACS direct to client brings only the chosen series; AI column refreshes when done
- **Download straight to the client with series checked**: the server downloaded only the chosen series, but the client pulled the **whole study** from the server (every series already there). Now the client brings **only the chosen series**, and only those count in the "arrived whole" check. This also applies to the copy into the local database (external drive).
- **AI column**: when an AI finishes, "running" goes away and the list rereads the study right away, showing what was saved (before, the column stayed empty until the next refresh).

## 0.100.139 — AI column recognizes every AI; AI menu on the series
- **Database AI column**: it only recognized a fixed list of series. Missing, among others: **coronary calcium**, **aorta**, **PET tumor burden**, **aligned dynamic**, **breast (density and calcifications)**, **spinal cord**, **autoPET, BraTS, FLAMeS**, **prostate (PI-CAI and zones)**, **liver stiffness** and the **tables** of every AI. Now every series written by an Ipê AI marks the study and the column shows the name (body composition, emphysema, liver lesions, nodules, calcium…). A new test checks every description the AIs write.
- **Right-click on a series ▸ AI**: the study's AIs, running on the **clicked series** (✔ = done, ⚙ = running). The ones suggested for the series are on top; the rest under "Other AIs (run on this series anyway)". With more than one series selected it is turned off.

## 0.100.138 — Deleting and copying from the server no longer freeze Ipê
Deleting a study, or copying/moving from the server to this computer, left the window stuck until it finished.
- The progress bar **no longer blocks the window**: you can keep using Ipê (open another study, browse the list, read reports) meanwhile.
- **Delete**: studies in progress **leave the list right away** and, if one cannot be deleted (lock, permission), it comes back with the warning.
- **Copy, move and send to the server** run in the background and the list refreshes at the end. One copy at a time; if you ask for another, Ipê tells you to wait.
- What you should **not** do meanwhile: reopen a study that is being deleted or moved, and close Ipê (the operation stops midway; what was already done stays done).

## 0.100.137 — Coronary calcium: bone, bronchus and noise leave the score
Two real exams (11/28/2026) scored far above the report (406 vs 27; 32 vs 0). Seen lesion by lesion, the error was the same: calcium **outside** the coronaries went through the region around the heart.
- **OS**: calcium **attached to bone, costal cartilage or bronchial wall** (the xiphoid tip and calcified cartilage are not in TotalSegmentator's bone mask) — the ≥ 130 HU island goes on, outside the region, for 30 voxels or more.
- **VA**: calcium **touching air** (within 2 mm of HU < −400): calcified bronchial wall, which fell into the LCX and RCA.
- **RU**: a **single-slice focus with maximum HU below 200** (adjustable in Settings ▸ CAD/AI ▸ Coronary calcium; 0 turns it off): probable noise.
- The three go into their own SEG segments and separate findings, **outside the score and CAC-DRS**, and a warning says how many foci were left out. In both exams the rules remove the false lesions; what remains is small, close to your report.
- New phantom test: calcium on the sternum, on the bronchus and isolated stay out, and the coronaries are unchanged.

## 0.100.136 — Height and weight columns in the database list
Request (11/28/2026): see weight and height as database columns; if the DICOM has none, be able to type it; what is typed stays only in the database.
- Two new columns, **Height (m)** and **Weight (kg)** (right-click the header ▸ Columns). They show what comes from the DICOM header (PatientSize and PatientWeight) and stay empty when the file has none.
- **Double-click** the cell (or F2) to type; empty deletes the typed value and goes back to the file's. Typed values are shown in italics and kept **only in the database** — the DICOM file is not changed. It is the same value the AI calculations (muscle index, BMI, SUV) already used.
- The file value is read once per study (150 studies per list refresh in older databases) and stored, so the list does not slow down.

## 0.100.135 — Myosteatosis: both cutoffs without BMI; contrast and kVp warning on muscle
- The myosteatosis cutoff was already chosen by BMI (< 41 HU if BMI < 25; < 33 HU if BMI ≥ 25, same for both sexes). **Without height or weight** the text now shows **both cutoffs**, without classifying.
- Series **with contrast** or **kVp ≠ 120**: warning that muscle density (HU) may be altered. The line is **not turned off**, because Martin's cutoffs came from routine CTs, many with contrast.

## 0.100.134 — Martin cutoff for the patient; kVp and contrast next to bone and liver
Suggestions (11/27/2026).
- **Body composition**: the Martin reference now shows **only the patient's cutoff** (sex + BMI: women < 41 cm²/m²; men < 43 with BMI < 25 or < 53 with BMI ≥ 25; myosteatosis < 41 HU with BMI < 25 or < 33 HU with BMI ≥ 25), already compared with the measured value ("below the cutoff" / "at or above").
- **kVp and contrast** go into the **bone** and **liver** finding numbers (findings window, OT table and Excel) and into the report sentence, e.g. "… in L1–L4 (120 kVp, without contrast).". They decide whether the cutoffs are valid. With kVp ≠ 120 it still only measures.

## 0.100.133 — OT table for every AI
Request (11/27/2026): "I want an OT for ALL the AIs, to be able to send it to the PACS". The global + per-AI choice already existed (0.100.124); most AIs just had no table.
- Every AI that did not save its own table (emphysema, nodules, body composition and bone, calcium, aorta, prostate, PET, cord, FLAMeS, BraTS and others) now saves an **OT table** (image) with its findings and numbers, named "Ipê · table". It says whether the physician reviewed it and is redone when the AI runs again.
- It follows the **Tables** option in Settings ▸ CAD/AI (all AIs) and the **Yes/No/As in all** choice in each AI, which overrides the global one. When off, the table is not even created.
- The table goes to the DICOM destinations with the SEG/overlay according to the boxes. AIs that already had their own table (TotalSegmentator volumes, liver, spine, neuro, cephalometry, mammography) do not get a second one.
- New test: table saved, redone without duplicating, and global/per-AI choice.

## 0.100.132 — Body composition and bone table, with DXA and the ROC cutoff
Report (11/27/2026): body composition only had the findings window; the combined table (like the one for liver MRI) was missing, to compare CT bone with DXA.
- **Reports ▸ Body composition and bone density: measurements and confirmations…** (and in the body composition tool menu, in the viewer): one row per study with muscle (SMA, SMI), VAT, SAT, liver, **L1** and **L1–L4** HU, the bone result, review status, who reviewed and when. Filters: reviewed, not reviewed, with bone, with DXA, with bone and no DXA.
- **DXA typed in the table itself**: "DXA spine (T)" and "DXA femur (T)" columns (double-click), kept with the study (also on the central server). The worse of the two counts; class: normal, osteopenia (T < −1.0) or osteoporosis (T ≤ −2.5).
- **Compare with DXA…**: AUC and **best cutoff** (Youden index) of the L1 and L1–L4 HU for osteoporosis and for low density, with sensitivity and specificity at the cutoffs the service uses today.
- Export CSV with the whole table (bone and DXA).
- New tests: table, saved DXA, window, CSV and the ROC analysis.

## 0.100.131 — Batch search with the external drive active lists the server's nodes
Report (11/27/2026): with a local database active, page "3. From where" of the batch search was empty and there was no way to choose which PACS to download from.
- **The batch node list now includes the nodes the server shares** ("… (via server)") when the active location is the external drive or this computer's database. Check, order and run as before: search and download go through the server and the exam enters the active location.
- New test: the batch list includes the server's nodes with the local database active.

## 0.100.130 — Server nodes show up with the external drive active
Report (11/27/2026): downloading from the server only worked with "Central server" active; with the external drive active the DICOM nodes did not appear.
- **The nodes the server shares now show up in search, PACS and batch search with a local database active too** (external drive or this computer's). The exam downloaded through them goes into the active location and the server deletes its copy once everything has arrived.
- The node configuration screen still shows only this computer's nodes.
- New test: with the local database active the list includes the server's nodes (and drops them without a connection).

## 0.100.129 — Opportunistic bone density on abdomen CT (L1 and L1–L4)
Request (11/27/2026): estimate bone density on conventional CT, without dual energy, to compare with spine and femur DXA.
- **New "Bone density (CT)" finding**, alongside body composition (same non-contrast abdomen CT series, same TotalSegmentator): the HU of the **trabecular bone of L1** and the mean of **L1 to L4** (volume-weighted), with median, standard deviation and ROI volume per level.
- **ROI inside the vertebral body**: 5 mm margin (removes cortex, pedicles and the posterior venous plexus) and only the central third of the vertebra (away from endplates and discs). The ROI is saved in the "Body composition · TotalSegmentator" series.
- **Provisional L1 result** with the cutoffs of Pickhardt et al. (Ann Intern Med 2013): ≤ 110 HU probable osteoporosis, ≤ 135 low density, 135–160 gray zone, > 160 no signs. The three cutoffs and the margin are editable in Settings ▸ CAD/AI ▸ Body composition.
- **No literature cutoff for L1–L4**: Ipê shows the HU and only compares if you type a service cutoff (0 = number only). To find yours, run the batch on exams with DXA and compare in Excel (Batch search ▸ AI results: the new columns come out on their own).
- With contrast or a kVp other than 120, it measures but **does not classify**; very dense bone (median > 300 HU) warns. Reference text, never a diagnosis.
- New tests: ROI only in trabecular bone, classification, editable cutoffs, contrast, no L1, non-axial series and the report sentence.

## 0.100.128 — PACS download straight to the client with the external drive active
Report (26/11/2026): on a client using the external drive database, "download straight to the client" from PACS and "download to my PC" in batch search left the exam only on the server (log: `'Repository' object has no attribute 'client'`).
- **The exam now goes to the active database** (external drive or this computer's) when the node belongs to the central server: the client reads from the server, saves to the active database and only then tells the server, which deletes its copy (same safety rules as before).
- The program now **keeps the central server connection** even when another location is active; without a connection the error says why ("no connection to the server").
- Tip: do not switch locations while downloads are running.
- New tests: PACS via server with the drive active (arrives whole, server deletes) and no server connection.

## 0.100.127 — Deleting many studies no longer freezes the screen
Report (26/11/2026): with the database on an external HD, deleting several studies left the program almost frozen.
- **Deleting runs on a separate thread**, with a progress bar ("Deleting studies… 12 of 40") and **Cancel** (what was already deleted stays deleted). The screen keeps responding; the list refreshes at the end and the errors (locked study, no permission) appear together.
- **Fewer disk round trips**: each file is checked by path (no `resolve()` and `exists()` per file) and deleted directly; on an external HD every round trip costs time.
- **Patients without studies are removed once, at the end**, not after every study (before, each study scanned the patients table and wrote to the HD).
- New tests: deleting in the background refreshes the list; never deletes a file outside the Storage; the patient cleanup at the end of the batch.

## 0.100.126 — Liver iron: Wood and Hankins formulas, chosen by the MR field strength
- **New**: the iron (LIC) of liver MR is calculated with **both calibrations**, and both are shown in the findings panel, the image summary (OT), the measured-livers table and the CSV/Excel: **Wood 2005** (`0.0254 · R2* + 0.202`, at 1.5 T; at 3 T R2* is divided by 2.05 first, as before) and **Hankins 2009** (`0.02802 · R2* − 0.45485`, on the scanner's R2*, never below zero).
- **The field strength is read from DICOM** (`MagneticFieldStrength`) and shown next to the iron. The main LIC and the suggested classification use, by default, **Wood at 1.5 T and Hankins at 3 T**; a field that is neither 1.5 nor 3 T still gets no estimate.
- Settings ▸ CAD/AI ▸ *Liver fat, iron and stiffness (MR)* ▸ **Iron (LIC) formula**: 0 = by field strength (default), 1 = always Wood, 2 = always Hankins. The choice only changes which of the two is the main one; both are still calculated.
- Measured-livers CSV/Excel: new columns `lic_formula`, `lic_wood_mgFe_g`, `lic_hankins_mgFe_g` and `campo_T`.
- **Note**: 3 T exams that used to come out by Wood with the Alam conversion now come out by Hankins on the raw R2*. Over 70 exams compared with the service's reports, this cut the 3 T bias from −0.56 to −0.07 mg Fe/g. The field conversion is a convention; the service's reports behave like Hankins without conversion.
- New tests: formula by field and by choice, both values in the result, and the floor at zero.

## 0.100.125 — The guide (F1) in Portuguese, English and Spanish, with everything the program does today
- **New**: the user guide now exists in **three languages** — `Ipe-guia-do-usuario.pdf` (Portuguese), `Ipe-user-guide.pdf` (English) and `Ipe-guia-del-usuario.pdf` (Spanish) —, each with its own source text (`tools/guia/guia.md`, `guia.en.md`, `guia.es.md`), its own fixed wording (cover, footer, notices) and the same figures. All three ship inside the program and in `docs/`.
- **F1 and Help ▸ User guide open the guide in the program's language**; if the chosen language has no guide, Portuguese opens. The site footer link also points to the PDF in the page's language.
- **Guide revised**: what was missing went in — the overview panel at the start of the guide, the section **What each AI saves in the study** (SEG, tables and check images, color overlay series, global and per-AI destinations), batch from a spreadsheet and exporting the AI results to Excel, the study link in Ipê Web, PACS straight to the client, "I forgot the password", the notice that AIs save to the location in use, among others.
- New test: the three guide texts have the same chapters, sections, tables and figures, and F1 picks the PDF by language.

## 0.100.124 — What the AIs save and send: SEG, tables and color overlay series
- **New** (your PACS does not show SEG): in Settings ▸ CAD/AI, the group **What the AIs save and send (all AIs)** has three boxes — **SEG series**, **tables and check images** and **color overlay series** — and a list of **destinations that apply to all AIs** (added to each tool's own). The boxes decide what goes to the destinations; the SEG and the tables always stay in the Ipê study (CAD/overlay and the measurements depend on them).
- **Color overlay series**: the study with the masks painted on (translucent fill and outline), **one image per slice, at the original slice position**, which any PACS scrolls. It comes from the saved SEG, so it works for **every AI that saves a SEG** (abdomen, spine, lymph nodes, emphysema, aorta, nodules, prostate…). It stays in the study (series `… · overlay colorido · Ipê`) and is sent along. **Off** by default (it takes space: one color image per slice); SEG and tables are on.
- **Per AI**: in each tool (abdomen, spine, lymph nodes, liver, breast, dynamic…) the **What this AI saves and sends** box lets you choose SEG, tables and color overlay as *As in all AIs / Yes / No*, and whether destinations are *those of all AIs and this tool's* or *only this tool's*. The AI's choice overrides the global one.

## 0.100.123 — Batch export of AI results to Excel
- **New**: right-click on studies ▸ **Export AI results (Excel)…**. Puts in one .xlsx what the AIs have **already saved** in the chosen studies (nothing is run): an *Exams* sheet (one per row, showing which AIs have results) and one sheet per AI, with each finding's numbers (the physician's corrections replace the AI's) and the review state; mammography adds density and vascular calcifications. It can anonymize (Case 001, 002…, no name, ID, accession or description). To run the AIs and export from a patient spreadsheet, keep using the batch.

## 0.100.122 — AIs save to the location in use (external drive); PI-CAI installer on Windows
- **Fixed (important with an external drive as database)**: the series generated by the AIs (dynamic alignment,
  elastography, implants, segmentations, spine levels, cephalometry, lymph nodes…) were saved in the **computer's**
  file folder even with the database on the external drive, and the drive's database stored that folder's path. On
  another computer (or without that folder) the thumbnail and the findings appeared, but the image showed *Could not
  read this image* and would not export. Now the AIs save in the file folder of the **location in use**, together
  with the database, and follow location changes. Retention/trash and the **Check and rebuild the database** window
  also use the location in use.
  - Series **already saved** before the fix still point to the computer where they were made (they open there); to
    open them on another computer, run the AI again on the study.
- **Fixed**: in Preferences ▸ CAD/AI, the "automatic / by hand only" label of Cephalometry, Skull indices and Lymph
  node levels was shifted after the dynamic alignment arrived (0.100.119).
- **Extra-models installer (Windows)**: uses a short temporary folder (`C:\ipe_tmp`) only during installation, so
  PI-CAI does not fail with *No such file or directory* because of the 260-character limit.

## 0.100.121 — Startup notices: AIs not installed and "Do not notify me again"
- **New notice when Ipê opens**: if this computer **does not have the AIs installed** (organ segmentation, or the
  extra models: MedSAM2, autoPET, BraTS, FLAMeS, spinal cord), a window says what is missing and offers **Install the
  segmentation** / **Install the extra models** or **Later**. It appears every time the program opens, until the AIs
  are installed.
- That notice and the **new version** notices (from GitHub and from the central server) now have a **Do not notify me
  again** box. Checked, the notice does not come back. To turn it on again: **Help ▸ Notify when a new version is
  out** and **Help ▸ Warn when the AIs are not installed**.
- The research models (prostate) and the breast dynamic alignment are not part of the notice: they are optional.

## 0.100.120 — Clear the Ipê cache
- New: **Settings ▸ Database ▸ Clear the Ipê cache…**. The window shows how much each item takes and clears only what
  you check:
  - **Viewer image memory** (images already read; they come back when the study is opened);
  - **Studies downloaded from the server** (client mode only; unchecked by default): the server keeps everything and
    the study downloads again when opened. **Open** studies, **protected (padlock)** studies and those the server
    **does not have in full** stay — before removing each one, the program checks with the server;
  - **Leftover temporary folders** (leftovers of AIs and reports from when the program closed midway, untouched for
    over 6 hours);
  - **Updates already downloaded** (installers of old versions).
- Never touched: the database, this computer's studies, the trash, the settings and the AI models.
- Fixed: when emptying the image memory, the used-memory count did not go back to zero.

## 0.100.119 — Breast dynamic: align the phases (motion correction)
- New AI **Breast dynamic: align the phases**: aligns the phases of the dynamic breast MR to each other **in 3D**
  (elastix groupwise deformable registration, the method of the old *dce-align* project, now with all slices
  together instead of one by one) and **saves in the study itself** the aligned phases ("Aligned dynamic 1…N · Ipê")
  and the post − pre **subtractions**. The original is untouched and the new images say in their header that they are
  AI-aligned, not an acquisition.
- **It only saves when worthwhile**: the registration measures how much of the |post − pre| residual it removed
  (contrast enhancement stays; only misalignment goes). Below the limit (default 12%) the study is left as is. When
  requested by hand it always saves.
- Runs **on the server when the study arrives** (turn it on in Preferences ▸ CAD/AI ▸ *Breast dynamic: align the
  phases*; off by default) and **by hand** from the AI menu of the database and of Ipê Web. One at a time; redoing
  replaces the previous one.
- Preferences: motion limit, save subtractions or not, deformation grid (32 mm) and destination nodes.
- **Separate install**: Settings ▸ CAD/AI ▸ *Install the breast dynamic alignment (elastix, ~1.5 GB)…*. elastix lives
  in its own environment; nothing else changes.
- Limits of this version: tested on synthetic studies (motion was simulated), **not yet on real studies** — always
  compare with the original; MR in multiframe (Enhanced) files is not supported yet; uses 1–2 GB of memory during
  registration; the aligned series are kept apart (the Dynamic window does not use them by itself yet).

## 0.100.118 — English (and Spanish) review of every screen
- **Every window, menu, message and AI notice** was checked with the program in English: about 270 texts that still
  came out in Portuguese were translated (AI completion and error messages, PI-RADS sentences, batch from
  spreadsheet, server errors, printing, SLA, hanging protocols, licenses of the research models).
- **Half-translated sentences**: a multi-line text ("Could not save:" + the reason) or one built from pieces came out
  with the beginning translated and the rest in Portuguese. The translator now only accepts the whole sentence.
- Database: the locations panel ("This computer's database", "My database", "Shared"…), the Origin, Database, AI,
  Priority, Status, Subspecialty and Deadline columns, "Hidden patient", "No comments", the window title and the user
  name follow the screen language.
- Viewer: tool button tooltips, hanging protocol step names ("1. Non-contrast"), window presets, toolbar rules, 3D
  and fusion labels.
- Ipê Web: suggested PI-RADS/BI-RADS classification, SUV and other labels.
- Kept in Portuguese on purpose: the **names of the DICOM series created by the AIs** ("Encéfalo", "Lesões
  hepáticas"… — the program recognizes them by name), the batch spreadsheet column headers, keyword lists and report
  templates.
- Fixed: **Profiles ▸ Capture from this computer…** raised an error when clicked.

## 0.100.117 — Check and rebuild the database
- **Settings ▸ Database ▸ Check and rebuild the database…** (administrator), like OsiriX/Horos *Rebuild Database* —
  without losing what only exists in Ipê (comments, lists, measurements, key images, reports, AI):
  - **Check** (changes nothing): images whose file is gone (Storage and referenced), Storage files outside the
    database, empty series and studies, patients without studies, series without thumbnail, empty folders; the
    report can be saved.
  - **Partial rebuild**: indexes what is outside, removes from the database what is gone from Storage (referenced
    ones only if checked — an unplugged external disk comes back), cleans the empties, redoes thumbnails.
  - **Full rebuild**: rereads the header of every file and updates the index; first saves a copy of the index
    (Backups/indice-….json.gz); can stop and continue later.
- Command line (server): `ipe-cli banco conferir | parcial [--referenciados] | completa | continuar |
  restaurar-indice <copy>`.
- The **spreadsheet batch** window is a normal window: it minimizes on Ubuntu.

## 0.100.116 — Patients without studies in the database
- A new series of an existing study (AI result, SR, capture) with the patient name written differently or without
  the birth date created a **patient without studies** — the footer could show "168 patients, 14 studies". Now a
  patient is only created with a new study.
- When Ipê opens (and on every deleted study), patients left without any study are removed from the database.
  Nothing is lost: a patient only exists through its studies.
- Reminder: deleting a study never deletes files that were only **referenced** (imported without copying to Storage).

## 0.100.115 — Ipê Web: the series strip follows the study
- Whatever is saved to the study shows in the series strip **without closing and reopening it**: a schema saved to the
  study shows at once (and saving again replaces the thumbnail); the rest (attachments, AI, report, whatever arrives
  from the PACS or desktop Ipê) shows within 20 s, or at once when you return to the tab. What was deleted from the
  study leaves the strip.
- Spreadsheet batch: **download only**. Ready-made template *Só baixar* (download only) and the option *Downloaded
  study: apply the arrival rules* (unchecked, the downloaded study just enters the database — no AI runs on it, not
  even the automatic arrival AI).

## 0.100.114 — Case lists with the database columns
- With a case list open, the table looks like the database one: the same columns, in the same order and width. In
  front only the narrow **No.**; **Case (list)** only shows when the list has case names. Before, both were wide and
  pushed Series, Images and the others off the screen.
- *The story of Ipê* got a timeline: the first line of code was written on 2026-09-18.

## 0.100.113 — Forgot username or password
- Login window: **I forgot the username or password…**. In **single-user** Ipê ("Only I use this computer"), it
  shows the list of users and saves a new password (reactivating the user if deactivated); it is audited with the
  Windows account. With several people or on the server, it explains the way (an administrator in Users); on a
  client, the password belongs to the central server.
- Command line: `ipe-cli redefinir-senha` lists the users on this computer and `ipe-cli redefinir-senha <user>` saves
  a new password — for when nobody remembers the administrator password (any mode except client).

## 0.100.112 — Ipê Web: AI markings as in desktop Ipê
- The **measurement lines** of the nasopharynx cephalometry and the skull indices (minimum area, soft palate, airway
  space, hyoid, tongue; Evans and the others) show in Ipê Web, in any plane that contains the line — as in desktop
  Ipê. Before, only the review image showed.
- The **AI segmentation** (SEG) shows as soon as the study opens in Ipê Web (the most recent one), as in desktop Ipê;
  before it only showed when the AI ran in the same session. It does not show if CAD/AI or SEGs are hidden; the
  others are in the segmentation button.
- Ipê Web's **Study link** moved into the send button (a menu with *Send to a DICOM destination…* and *Study link
  (no password)…*): the extra button pushed others into » even on 1920 px screens.

## 0.100.111 — Batch on the client: the study comes as soon as it reaches the server
- Spreadsheet batch on the Ipê client, with **Also bring the studies to this computer**: each study starts coming to
  this computer's database **as soon as it reaches the server from the PACS**, without waiting for the line's AIs,
  sends and printing (before, it only came at the end of each line). At the end of the line, only what is missing
  comes again (the AI series).
- Deleting from the server only counts after that final copy, and the server checks the client's image count: if any
  is missing, it asks for the copy again instead of deleting.
- The batch log shows each study that reached this computer (or did not arrive whole). Closing the window while the
  batch is bringing studies asks for confirmation: studies only come while the window is open.

## 0.100.110 — PACS: download straight to the client
- Ipê client, **PACS** window: button and right-click **Download straight to the client**. The node sends to the central
  server, the server passes the study to this computer's database and **deletes its own copy once the whole study has
  arrived here** (up to 3 retries for anything missing). Whatever was already on the server before stays there. The
  server does not run arrival rules on a pass-through study; this computer's rules run when it arrives. Logged in the
  access log (`transito_apagado`).

## 0.100.109 — Study link also from Ipê Web
- **Study link (no password)** button on the Ipê Web viewer toolbar (users who can export): for whom, what else the
  link can do (AI, send, attach), validity; **Create and copy**; the study's links with **Revoke**. Hidden in a
  session opened by a link (a link does not create another).

## 0.100.108 — Study link (Ipê Web), no password
- Right-click a study ▸ **Create study link (Ipê Web)…**: a link that opens **only that study** in Ipê Web, straight
  in the viewer, **without a password** — no list, no database, no report. On creation: for whom, what else the link
  can do (**run and review AI**, **send to the PACS**, **attach PDF and images**) and how long it lasts (1, 3, 7 or 30
  days). The window lists the study's links (uses, expiry) and **revokes** them — whoever has one open loses access
  immediately.
- Security: random token per link (the server stores only its hash), after the "#" and removed from the address bar;
  the server only lets through the allowed routes and that study's UIDs; wrong attempts per IP are limited; creation,
  use, denial and revocation are audited. Creating a link requires the export permission.

## 0.100.107 — Batch on an Ipê client: bring to this computer and delete from the server
- In the batch's **What to do** step (Ipê client), with **Also bring the studies to this computer** checked, the
  delete option now says what it does: **delete from the server the studies the batch downloaded from the PACS, after
  they arrive complete on this computer**. The client only tells the server once the study has fully arrived (it
  retries what is missing, up to 3 times); what was already on the server before the batch is never deleted.

## 0.100.106 — Mammography in Ipê Web: density, calcifications and silicone removal on demand
- In the **AI** tab of Ipê Web (and right-click ▸ AI in the database), mammograms list **Breast density (BI-RADS)**,
  **Breast arterial calcifications** and **Silicone implant: remove the silicone**. They run on the whole study, in the
  server queue, without the segmentation package. "Remove the silicone" runs even with the on-arrival correction off:
  useful for older studies that arrived before it.

## 0.100.105 — Ipê Web: the study opens while it arrives; installer with "windows" in its name
- **Opening link**: a study coming from the PACS opens as soon as the first images arrive; new series join the strip
  and a series that grew is reloaded in its viewport, on the same image, with a notice of how much has arrived.
- The Windows installer is now named **`Ipe-<version>-windows-installer.exe`** (like the Linux and macOS packages).
  Automatic updates recognize both the new and the old name.

## 0.100.104 — Ipê Web: keep me signed in for 1 day
- **"Keep me signed in on this computer (1 day)"** at the Ipê Web login: the login works in every browser tab and in
  opening links (`#/abrir?…`), even when idle, for 1 day. "Sign out" forgets it in every tab. Unchecked, it stays as
  before (this tab only, 12 h idle). The server logs it in the audit; the administrator can turn it off
  (`web.manter_conectado`).

## 0.100.103 — Ipê Web: open by external call
- **Opening address**: `…/web/#/abrir?acesso=12345` or `…/web/#/abrir?id=98765&data=20261123&mod=MR` (also `uid=`).
  Ipê Web searches the server; if not found, the PACS nodes the server shares, **downloads and opens** it when it
  arrives, with progress on screen. More than one study: a list to choose from. Login is still required (without a
  session it asks for the password and returns to the address). Date as YYYYMMDD, YYYY-MM-DD or DD/MM/YYYY.

## 0.100.102 — Liver MRI summary as an image
- The liver AI (fat, iron, stiffness) saves a **summary image (OT)** in the study, like the breast density one:
  series "Fígado na RM: resumo (Ipê)" with PDFF and grade, dual echo, R2*, estimated iron (LIC), stiffness and range,
  each result and who reviewed it. It is redone at every review in AI findings (desktop and Web): it shows the
  corrected numbers and goes from "not reviewed" to "reviewed". It goes to the configured destinations too.

## 0.100.101 — AI from the database, AI queue, liver table
- **Right-click a study ▸ AI**: the study's AIs, as in the viewer's AI button, each with its options (suggested
  series, redo, another series); those the rule left out under *Other AIs*. Several studies: the AI is queued on all.
- **AI queue**: requesting an AI while another runs on this computer is no longer blocked — it joins the queue and
  starts by itself (shown in AI tasks, where it can be removed).
- **Reports ▸ Liver MRI (steatosis, iron, stiffness): measurements and confirmations…**: the table of every study
  with the liver AI, like the breast density one, with filters and CSV.
- **"On this computer" column** on an Ipê client: the server's study is also here, complete or partial.
- **Batch from spreadsheet**: a study already in Ipê goes through the arrival rules (automatic AI, routing,
  printing), like a downloaded study (option checked by default in the "What to do" step).
- Release notes: macOS is no longer "experimental".

## 0.100.100 — Ipê client: AIs on the server or on this computer
- **Preferences ▸ CAD/AI ▸ On an Ipê client, run the AIs**: **on the central server** (default) — the AI requested
  in the viewer goes to the server queue and the result comes to the open study — or **on this computer**, and then
  the generated series and findings **go up to the server automatically** (before, the series stayed only in this
  computer's cache).
- New profile permission **Run the AIs on this computer** (by default: administrator and physician). Without it, or
  without the AI package installed here, the AI goes to the server, with a notice.
- **Batch on the client**: with "on this computer", the server searches and downloads, asks this computer for the
  AIs, collects the result and goes on with sending, printing and exporting.

## 0.100.99 — batch: what to search by, and in which order
- **Batch from spreadsheet ▸ Find the study**: you choose **what to search by and in which order** — Study UID,
  accession number, ID + date + modality, ID + date, ID + modality (any date), ID only (any date). Ipê tries the
  first one checked; if it finds nothing, the next. With "ID only" or "ID + modality", rows without a date are
  processed too.
- New column **Ipê: found by** (which attempt found it); for "not found", the note lists the attempts used.
- The breast template searches only by UID, accession and ID + date + MG.

## 0.100.98 — batch: why it was not found
- **Batch from spreadsheet**: when a study is not found, the note now says **why**: the node error (if the search
  failed); the studies the node returned that the filter removed (ID, date, modality); or, searching again by ID
  only, whether the patient has studies on **other dates or modalities** (with the closest ones) or none at all.
- PACS that does not filter by modality in the query: the batch searches again without it and filters in Ipê.

## 0.100.97 — batch from spreadsheet
- **Network ▸ Batch from spreadsheet…** (replaces the breast batch): for each row of a spreadsheet (CSV, XLSX or
  ODS), Ipê finds the study — by Study UID, accession number or ID + date, with a day tolerance, modality and
  "description contains" — first in its database, then in the checked nodes, in order, and does what you choose:
  run AIs, check the MRI protocol, send to nodes (originals, results or both), **print the AI review series**,
  **export** (PNG, one PDF per study, DICOM) and delete what came from outside.
- Each column's type is guessed from its title and can be corrected in the preview. A row with only the ID and
  no date is skipped.
- Output: the original spreadsheet with Ipê's columns, **one tab per AI** with the numbers, Summary and README.
  **Anonymize** replaces patient data with "Case 0001…" and keeps the key in a separate file.
- **Simulate** (only searches and counts), saved **templates** (the breast one is built in), **time window**
  (e.g. only 8 pm to 6 am), stop and resume. The log shows no patient names.
- **On an Ipê client, the batch runs on the central server** (its shared nodes, AIs and printers): the window
  follows it and, at the end, downloads the spreadsheet and the exported files. **Also bring the studies to this
  computer** copies each finished study to the local database (the server deletes what it downloaded only after the
  copy).

## 0.100.96 — AI menu translated; liver MRI on the site
- **Ipê in English or Spanish**: in the AI menu, the reason an AI does not apply to the study ("the study has no
  CT", "not found in the study: Skull and brain") showed in Portuguese, sometimes mixed. It now follows the chosen
  language.
- **Site**: new page "Liver MRI: fat, iron and stiffness", with a short video (maps and liver mask, AI findings
  and the stiffness review series) on an anonymized study.

## 0.100.95 — fixes: liver stiffness and database columns
- **Liver stiffness was not measured**: the calculation used a library (SciPy) the program does not install — on the
  user's computer the elastography step failed silently and the **Liver** button showed only fat and iron. It now
  uses only what Ipê already has.
- **Database columns**: a column the user turned on (e.g. **Added on**) was checked in the menu but missing from the
  table when the program opened — it had to be turned off and on again. It now shows on login.

## 0.100.94 — liver stiffness on MR elastography; scanner screen saves anonymized
- **Automatic liver stiffness (MR elastography)**: the **Liver** button (fat and iron) now also measures stiffness
  when the study has MR elastography (MR-Touch and similar) — no neural network in the measurement, like a manual ROI:
  the TotalSegmentator liver ≥ 5 mm from the edge, within the scanner's confidence area (the checkerboard of the
  masked elastogram), without the large vessels (from the acquisition's own magnitude). Area-weighted mean (the one
  for the report), median, p25–p75, area, slices, fraction of the liver within confidence and heterogeneity; with two
  acquisitions, both. Reference range (2D, 60 Hz) as text and a suggested classification. New series **"Liver
  stiffness: automatic ROI"** with the color elastogram, the ROI and each slice's value, to check.
- **Anonymization: scanner screen saves** (color elastogram, graphs — ImageType "SCREEN SAVE", Secondary Capture): the
  scanner burns the name, age, birth date and date into the screen header and still says there is no burned-in
  text. In anonymized export and case packages these screens now lose the whole header and footer. **Studies
  exported earlier with screen saves should be exported again.**

## 0.100.93 — MRI protocol check; vascular calcifications with implants
- **MRI protocol check** (Network ▸ MRI protocol check…): every incoming MRI is compared with the reference protocol
  of the study and scanner — missing or extra series, plane, 2D/3D, sequence, TR, TE, TI, flip angle, ETL, NEX,
  thickness, slice spacing, matrix, FOV, bandwidth, field, b-values and contrast, with per-protocol tolerances.
  **Build all from the archive** registers the dominant protocol of every study × scanner in the database at once; a
  good study can also become the reference. Results in the new **MRI protocol** column of the database (and ⚠ next to
  the name), in the study check (right click ▸ Tools) and in the *Checked studies* tab, with CSV.
- **Vascular calcifications in breasts with implants**: the implant edge was still counted as "calcification" in some
  views (and in the scales). The mammography implant mask (the same as "erase the implant") is now left out too, and
  the implant-corrected copy is not measured (the original is). Use "Measure again" on implant studies already
  measured.
- Translations: "right/left breast" and "none" in the calcification window; the "For the PACS to send here…" note in
  Network ▸ This computer.

## 0.100.92 — C-GET with compressed series, "All" filter in English and translations
- **C-GET**: when the requester accepts only uncompressed syntaxes, Ipê now decompresses JPEG-LS/JPEG 2000 series
  on the fly instead of leaving them behind (the study used to arrive without those series).
- **PACS search, database and case lists**: with the program in English or Spanish, the "All" modality was sent
  as "ALL" and found nothing.
- Missing translations in DICOM management (send queue, statuses, scheduled rules and weekdays), printing (films
  dashboard, unregistered sources, sends, "any") and the film composer (help and copies).

## 0.100.91 — vascular calcifications marked for B/W monitors and the PACS
- **Breast arterial calcification marks**: instead of red (dark gray on a B/W monitor), a **white outline with a
  black edge** ~1 mm around what the network found and **numbered arrows** at the ends of each vessel. In the window,
  Ipê Web and the marked images sent to the PACS (Secondary Capture) — confirm an old study again to redo its images.

## 0.100.90 — redo on every AI; the AIs in the Settings ▸ CAD/AI menu
- **Redo on the study for every AI**: organs, spine, cephalometry, head indices, lymph node levels and the common
  ones; breast density and arterial calcifications ("Redo the measurement on the study"). It uses the series the
  AI's rule picks; also in the AI button list.
- **Settings ▸ CAD/AI** lists every AI (there were six); each item opens the AI's page.

## 0.100.89 — redo the AI on the study
- **Redo on the study**: each AI menu (Liver, Composition, Nodules and the others) has "Redo on the study (preferred
  series in Settings)…" — before, with findings in the study, it could only be redone on the open series. It asks
  whether to discard the findings already reviewed.

## 0.100.88 — suggested classification of liver fat and iron
- **Suggested classification** in the AI findings window (new column and a table of the scales, as for breast
  arterial calcifications): steatosis by PDFF (5% threshold and Tang 2015 estimated grade) and iron overload by LIC
  (< 1.8 normal; 3.2–7 mild; 7–15 moderate; > 15 severe). Correctable; the report sentence uses the one that holds.
  Also in Ipê Web.

## 0.100.87 — liver iron on MRI from the right map; water-fat swap
- **Liver iron on MRI (important)**: on GE MRI with IDEAL IQ, the "WATER: IDEAL IQ (R2\*)" series (and "FAT: …")
  was taken as the R2\* map — "(R2\*)" is the sequence name — and, coming after the map, replaced it: the iron came
  from the water or fat signal. Redo the iron of studies measured before. The ImageType now decides.
- **Water-fat swap**: liver voxels above 60% while the rest is well below are left out of the PDFF, with a warning;
  with high R2\*, a warning that the PDFF is less reliable.

## 0.100.86 — AI findings in the export; assembled sentences translated
- **AI findings in the export**: the DICOM export (folder, .zip, anonymized copy in the database) carries the
  studies' AI findings in an `IPE_ACHADOS.json`; importing it into another Ipê brings them back with the state of
  each one. Anonymized, without the reviewer or the note.
- **English and Spanish**: sentences assembled from parts (such as the end of Lung nodules, "no nodule candidate
  (plus 1 below the minimum diameter)") came out half in Portuguese; now each part is translated.

## 0.100.85 — AI on the viewport series; emphysema on the parenchyma series; fewer out-of-memory failures
- **"… on this series"**: each AI's menu item runs on the active viewport's series, even when it is not the preferred
  one in Settings (some AIs used to switch to the preferred one). On error, the message names the recommended series
  — also in Ipê Web, when the viewport series is chosen.
- **Emphysema**: the preferred series is now the parenchyma/lung one (`PARENQUIMA|PULMAO|…`), and the button no longer
  swaps a sharp-kernel series for a soft one. On a study with both, the parenchyma series (with the 0.100.81 noise
  reduction) matched the report; the mediastinum series did not.
- **Memory**: in fast mode, a very thin series (e.g., a 0.6 mm chest CT) enters TotalSegmentator already reduced to
  1.5 mm, and the masks return to the original grid. TotalSegmentator helper processes no longer stay stuck (about
  2 GB each) when the AI crashes — before, the next AI also ran out of memory.

## 0.100.84 — Export: choose the series
- In the **Export** window (and in **Anonymize a copy**), the **Choose the series** box lists each study with its
  series so you tick only those to export, with **All** and **None**. It applies to DICOM, images and the anonymized
  copy in the database; a study with no series ticked is left out.

## 0.100.83 — Desktop Ipê no longer freezes with the embedded server
- When desktop Ipê is also the server, the background preparation of recent studies for Ipê Web read the headers
  with 8 threads and took turns away from the window, which showed "not responding". This preparation now reads one
  file at a time, with a pause; browser requests are still fast, in parallel.
- A DICOM element with an invalid value (common in private tags) dropped the whole image from the Ipê Web metadata
  and filled the log; now only that element is left out.
- **Emphysema**: the noise filter of 0.100.81 depended on scipy, which is not in the installed Ipê ("No module
  named 'scipy'" when saving); it now uses numpy only, with the same result.
- Linux: the system dialog showed "IpÃª" instead of "Ipê".

## 0.100.82 — Fix for "operator torchvision::nms does not exist"
- **torchvision** came in indirectly (nnU-Net → timm) from PyPI, built for another PyTorch, and a `pip install` of the
  extra models could replace the CPU PyTorch; with the pair mismatched, TotalSegmentator (emphysema and everything
  else) and the spinal cord install stopped with *operator torchvision::nms does not exist*.
- PyTorch and torchvision now install **together, from the same index**, and are pinned for later installs.
  **Install the extra models** checks the pair first and, if they do not match, reinstalls both (fixing an
  environment that is already broken). A task that fails for this reason says what to do.

## 0.100.81 — Emphysema: fewer false dots on noisy series
- **Emphysema (%LAA−950)**: on a noisy series (sharp kernel, or tracheal air with a standard deviation above 30 HU)
  Ipê applies a light Gaussian filter (σ 0.8 mm) before the threshold, so noise no longer shows up as "emphysema"
  scattered across the lung. The finding says when this was done; turn it off in Settings ▸ CAD/AI ▸ Emphysema.
- The **Emphysema** button measures on the study's soft-kernel series when the viewport one has a sharp kernel.

## 0.100.80 — Ipê Web: PACS search with Today/Yesterday, exam number and sortable columns
- In the Ipê Web PACS search: **Today** and **Yesterday** buttons (they set the date and search), the **Exam no.**
  field (Study ID; the accession number stays in the Accession field) and the **Accession** and **Exam no.** columns.
- **Sorting**: clicking a column title sorts by it; clicking again reverses (▲/▼).

## 0.100.79 — Prostate MRI: PI-RADS v2.1, automatic volume and separate research models
- **PI-RADS** (button in the viewer and in Ipê Web, on prostate MRI): PSA and date, volume by the ellipsoid (the
  three diameters, or **Take from the rulers**) or by the automatic segmentation, and the **PSA density**; each lesion
  with the zone, the **sectors** (click on the map), size, T2, diffusion, DCE, **ADC from the viewport ROI**,
  extraprostatic extension and the linked image. The **category** follows the PI-RADS v2.1 rule (peripheral zone by
  diffusion, with DCE; transition zone by T2, with diffusion), with warnings when size and score do not match, and
  can be overridden by hand.
- **Outputs**: the painted sector map (study scheme), the **PI-RADS SR** ("Save to study"), the report text and the
  new report template **Multiparametric prostate MRI (PI-RADS)**, with the fields `{pirads_achados}`, `{pirads}` and
  `{prostata_volume}`.
- **Automatic prostate volume** (TotalSegmentator, on the axial T2): volume and extents along the three axes, SEG and
  finding; the volume goes into PI-RADS and gives the PSA density.
- **Research models, optional and outside Ipê**: prostate zones (MONAI/Prostate158) and suggested lesions (PI-CAI,
  CC BY-NC-SA 4.0 weights). Nothing ships with the installer: the program shows the license, the person accepts
  "research and teaching use, non-clinical, non-commercial" and only then downloads (the PI-CAI weights are checked by
  SHA-256). Suggestions come in as lesions to be checked, and everything is marked **"research model — not for
  diagnosis"** (screen, SEG, SR and report). Settings ▸ CAD/AI ▸ Research models.

## 0.100.78 — Mammography: four quadrant areas, sync off, SR without review and sending to the PACS
- **Quadrant zoom with four areas** (desktop Ipê and Ipê Web): posterior and superior → anterior and superior →
  posterior and inferior → anterior and inferior → whole breast (Q key; Shift+Q goes back). The quadrant moves in all
  viewports together by default; the **Quadrant together** button on the mammography bar turns it off during the exam.
- **In mammography, all synchronizations are off by default** (zoom and pan, window and scrolling), in desktop Ipê
  and Ipê Web, and are kept separately from other modalities. Anyone who had turned on mammography scroll sync is
  set back to off once.
- **Density and vascular calcifications without review** (optional): an incoming mammogram is measured and the SR,
  the marked images and the summary are saved right away, marked as not reviewed. When opening the exam you can still
  confirm or correct: the SR is redone.
- **Sending to the PACS**: the chosen nodes receive the SR, the marked images and the summary once saved (without
  review or after confirming). Settings ▸ CAD/AI ▸ Density and calcifications, and Administration ▸ AI automations in
  Ipê Web.

## 0.100.77 — Ipê Web: quadrant zoom in mammography
- **Quadrant zoom in Ipê Web mammography**, as in desktop Ipê: **Quadrant zoom** button on the mammography bar or the
  **Q** key (**Shift+Q** goes back). Posterior and superior → posterior and inferior → whole breast, in all viewports
  of the stage together, each on its own side: the chest wall stays on its edge and the breasts stay mirrored.
  Scrolled tomosynthesis keeps the quadrant; the second screen follows; changing stage returns to the whole breast.

## 0.100.76 — Ipê website with videos per task; more translated screens
- **Ipê website** (GitHub Pages: <https://filipebarra.github.io/ipe/>), in English, Portuguese and Spanish,
  organized by everyday task — read a study, mammography, breast MRI, PET/CT, AI, reports and diagrams, teaching with
  cases, server and Ipê Web. Each task has a short video recorded in Ipê itself (anonymized example studies), the steps
  and where each thing is. The "How to build a course with cases" tutorial is in the three languages. The site is
  generated from `site/conteudo.py` and published automatically on every change.
- **Translations**: in English and Spanish, form labels (for example, the Organize list window), dialog buttons with
  their own text (Save, Delete diagram…), the Database column headers and the mammography "stage:" now show
  translated.

## 0.100.75 — Ipê Web: marks on mammography, X-ray and ultrasound show up again
- **Saved marks reappear** in Ipê Web on images without a frame of reference (mammography, X-ray, ultrasound):
  arrows, texts and measurements made in desktop Ipê or in Ipê Web itself were saved but did not come back on screen
  when the exam was reopened.
- **Mammography**: in the mammography hanging (which puts images from several series in one viewport), marks are now
  fetched by the real series of the images.
- **Case package**: as a result, marks on mammography cases show up on "Show the result".

## 0.100.74 — Guide diagrams separated from the report: Diagram button in the viewer and templates in Settings
- **Diagram button in the viewer** (desktop Ipê and Ipê Web): opens the *Exam diagrams* — new, draw, delete and
  **Save to the exam** (saving again replaces what was there). The diagram belongs to the exam and needs no report.
- **In the report, just include**: the **Diagrams in the report** checkbox (like key images) puts the legend in the
  text, the figures in the PDF and, on signing, the diagrams in the DICOM SR. Without it the report carries no
  diagram. The drawing strip left the report window.
- **Templates in settings**: **Settings ▸ Diagrams ▸ Diagram templates** in desktop Ipê and **Administration ▸
  Diagram templates** in Ipê Web (new from an image, blank, edit, copy, hide, restore, delete). The template picker
  is now only for choosing.
- If you already had diagrams from 0.100.72 and 0.100.73: they stay in the exam, but go into the report only with
  the checkbox checked.

## 0.100.73 — Guide diagrams: save to the exam without a report, and register or change templates (desktop and Web)
- **Save to the exam**: in the diagrams strip (desktop Ipê and Ipê Web), saves at once the figures (series "Esquemas
  do laudo") and an SR of the diagrams alone, without signing or saving the report — like the segmentation table and
  the density summary. Saving again replaces what was there; on signing, the report SR carries the diagrams.
- **Templates in Ipê Web too**: whoever may configure uploads an image (**New template from an image…**) or starts
  from an empty sheet (**New blank template…**), in the browser or in desktop Ipê.
- **Change existing templates**: **Edit template…** opens the template with the drawing tools — what you draw becomes
  part of it in every exam — and changes its name and group. **Save as a copy** makes a new template; Ipê's own
  templates can be **hidden** or **restored to the original** (the original drawing is never lost); your own can be
  deleted.

## 0.100.72 — Guide diagrams in the report (face, body, thyroid, breasts, prostate), in Ipê and Ipê Web
- **Guide diagrams**: in the report window (and in the Ipê Web report), **New diagram…** opens a base drawing to mark
  the findings: face (front and profiles), body (front and back), thyroid with cervical levels, breasts and the
  prostate sector map. They are Ipê's own drawings; whoever may configure can register their own from an image.
- **Tools**: numbered point, ellipse, arrow, freehand, text, move, delete and undo, in six colours. In Ipê Web they
  work with mouse, finger or pen.
- **Prostate**: a click paints the sector with the category (PI-RADS 1 to 5); the 41 sectors of PI-RADS v2.1.
- **Linked to the report and to the images**: each numbered mark has its description; **Insert the legend into the
  report** (and the `{esquemas}` template field) takes the list to the text. **Link to the open image** ties the mark
  to the image in the viewer, which becomes a key image.
- **Where it goes**: the figure goes into the report PDF; on signing, it goes to the exam as a DICOM image (series
  "Esquemas do laudo") and is cited in the DICOM SR, with each mark's position and linked image. With a diagram the SR
  becomes an Enhanced SR (Basic Text SR does not allow coordinates); without one, nothing changes.

## 0.100.71 — Ipê Web: Administration (users, DICOM nodes, DICOM printers, AI automations)
- For **administrators**, the Ipê Web exam list gains the **Administration…** button, with five tabs:
  - **Users**: create, edit, enable/disable, reset password and delete; **Roles and permissions…** with the table of
    what each role may do. Same rules as desktop Ipê (password of 6+ characters; one active administrator always
    remains; nobody deletes themselves). Disabled, deleted or password-reset users lose their open sessions at once.
  - **DICOM nodes** (DIMSE and DICOMweb) with **Test network**, and the **identities** (calling AE). Password, token
    and secret never come back to the browser: an empty field keeps what was stored.
  - **DICOM printers**, with **Test connection**; renaming follows the print destinations.
  - **AI automations**: the tools of Preferences ▸ CAD/AI — what runs by itself on arrival, on which exams and series,
    and where the result goes.
  - **Access log**, with filters.
- **Temporary password in Ipê Web**: whoever signs in with the password given by the administrator must change it
  before anything else (previously only desktop Ipê asked). **Change my password…** is in Administration ▸ Users.
- Every change goes to the access log with the name of who made it.

## 0.100.70 — Ipê Web: dragging a series thumbnail is no longer "attach"
- In Ipê Web, dragging a series thumbnail onto the viewer showed "Drop to attach to the study" and could attach the
  thumbnail itself. The browser puts the thumbnail image in the drag, and Ipê took it for a file from the computer.
  Now only what comes from outside the page is an attachment; the series goes to the viewport.

## 0.100.69 — Research: batch density and calcifications for the mammograms of a list
- **Network ▸ Batch density and calcifications (spreadsheet)…**: from a spreadsheet (.xlsx or .csv) with the patient
  ID and the mammogram date, Ipê finds each exam (in its database or in the PACS), downloads it, measures density (NYU
  network) and vascular calcifications (SCU-Net) and saves a spreadsheet with the original columns and Ipê's beside
  them: density category and probabilities; grade, area (worst breast, per breast and per view) and the estimated
  scales (CSBI, Margolies, Loberant, BAC-SS); implant; warnings; Study UID and accession.
- Checks the birth date (optional), deletes from Ipê what it downloaded only for the batch (what was already there is
  never deleted), can stop and resume, retries the failures, and has "how many rows now" to test with a few.
- These are the automatic measurements, unconfirmed: check a sample before analysing.

## 0.100.68 — Print jobs and film dashboard in Ipê Web
- **"Print jobs…" button in the Ipê Web exam list**, for **administrators and technologists**: desktop Ipê's Print jobs
  tab, served by the server.
  - The list of what arrived through the DICOM printer, what was composed, and films that came inside the exam, with
    search, filter (received, composed, sent, held) and auto-refresh.
  - The **sheet** beside it (◀ ▶, Enlarge), the job details and the **sending history**.
  - **Identify patient…** with header **OCR** (read on the server); once confirmed, the film follows its rule.
  - **Send to…** any **destination registered on the server** (no sharing needed), with a sheet template;
    **Reprint…**, **Merge as pages**, **Delete** and **Held…** with **Release**.
  - **Dashboard** tab: the cards, films per month, by modality and by creator, the list and **Export CSV**.
  - Print settings stay in desktop Ipê. Everything done from the browser goes to the access log.
- **Sturdier server**: each browser request that needed the main thread (film, printing, AI) left a Qt object behind;
  with many of them the server could crash or hang while writing a sheet to PDF. Fixed (found by this version's tests).

## 0.100.67 — Structures: scissors, one-click outlining, seeds; pharmacokinetics (Tofts, Ktrans)
- **Structures panel, new "More tools" tab** (Undo/Redo serve both tabs):
  - **Scissors**: draw a shape (freehand, rectangle or ellipse) and the structure is cut by it — erase inside, erase
    outside or fill —, on the slice or through all slices, in any plane.
  - **Level tracing**: click and drag over the lesion; the region bounded by the line of the same intensity as the
    point is added (bright or dark lesion), following the mouse.
  - **From the longest diameter**: draw the longest diameter and get the 3D outline in a new structure, with longest
    diameter, short axis and volume; **Adjust** redoes the outline at once, and a warning shows when contrast is poor.
  - **Hollow (shell)** inwards, outwards or half each side; **Smooth** (median, opening, closing).
  - **Automatic threshold (Otsu)** and **Fill by range**; **Split islands into structures** (one lesion per row).
  - **Grow from seeds**: strokes on the lesion and strokes on the background; each voxel goes to the seed it connects
    to through the path of least intensity change.
- **Dynamic: Ktrans (Tofts)… button** — **Ktrans**, **ve**, **kep** maps (and **vp** with extended Tofts) and the
  same numbers per ROI in the table and in *Copy values*. Population arterial input (Parker) or an ROI in an artery;
  TR and flip angle read from the exam; assumed tissue T1 (editable). The dialog and the panel **warn** when temporal
  resolution is routine (one phase per minute): Ktrans is then indicative, not absolute.
- The new computations were checked with synthetic data (simulated shapes and curves); on real exams, check the
  outline and read the Tofts warning.

## 0.100.66 — Web management in the page's language; weekdays in the rules
- **DICOM management in Ipê Web**: progress, summaries, each study's details, the queue and the rules' reports now come
  in the page's language (English or Spanish) — the server used to send them in Portuguese only.
- **Rule schedule** (desktop Ipê and Web): days are shown as "Mon to Fri" or "Mon, Wed, Fri" — they used to be
  initials, and the wrong ones.
- Translations: a text with several generic gaps no longer wins over a more specific one.

## 0.100.65 — DICOM management in Ipê Web: the Automatic tab
- **Automatic tab** in the browser's DICOM management (administrators): create, edit, duplicate, turn on/off, delete
  and **run now** the scheduled rules — the same ones as desktop Ipê (kept in the database). The editor has everything
  the window has: modalities and identities, destination, what to send, period, schedule (every N minutes or every
  day at a time, per weekday) and retry on error.
- **Last report** of each rule (completed now, with errors, offline, another Study UID) and **history**.
- The rules run on the server; changes go to the access log, with the user.

## 0.100.64 — Ipê Web: the browser translator no longer touches the page
- The browser offered (or applied by itself) a page translation and replaced Ipê Web's texts with nonsense. The page
  now tells the browser not to translate; Ipê Web's languages remain the program's own.

## 0.100.63 — DICOM management in Ipê Web (administrators)
- **DICOM management… in the Ipê Web study list**, administrators only: check that the modalities' studies are in the
  PACS (per study and per series) and send what is missing or the whole study, to the PACS or another destination —
  the same routine as the desktop Ipê window.
- **Runs on the server**: the server talks to the modalities and the PACS (with its AE or the chosen identity); the
  check and the sending continue with the page closed. All the server's DIMSE nodes are shown, with no need to share
  them with the clients. **Test** (C-ECHO) on each node.
- Send queue, re-check after sending, "only those with a problem" filter, CSV and access log with the user.

## 0.100.62 — HTTPS server: Ipê Web no longer disappears; http:// leads to https://
- **Server with a certificate (HTTPS)**: a connection that opened and said nothing (the browser pre-opening
  connections, a phone that went to sleep) stalled the whole server until it was closed — Ipê Web and the clients
  stopped being served and only came back after a restart. The HTTPS handshake now runs per connection, with a 20 s
  deadline.
- **http:// on the HTTPS server**: instead of failing, the browser is sent to https:// at the same address.

## 0.100.61 — opening time of desktop Ipê in client mode in the server log
- In client mode, each "Abertura (…)" line of desktop Ipê (first image, by stage — including the wait for the server —
  and what arrives later) also goes to the server log, as "Abertura cliente (…) | user@computer | version". Versions
  and computers can be compared without going to the client machine.

## 0.100.60 — tomosynthesis opens fast; automatic calcifications; series placed from outside in the dynamic (Web)
- **Opening mammography with tomosynthesis**: each slice re-read the whole file header and decoded while holding the
  program; the header and slice locations are now read once and decoding runs in parallel (in the test: from ~8 s to
  ~1.5 s to the first image; scrolling slices is lighter too).
- **Automatic vascular calcifications**: the measurement on arrival and in the database check failed on every image
  (internal error); fixed, and the mammograms in the database are checked again on the next start.
- **Ipê Web, dynamic**: a series placed in a frame from the series list (not from the frame label) now follows by
  patient position — it used to follow the slice number and got lost when scrolling.
- No "thumbnail failed" warning for series without images (SR).
- **Ipê Web: opening time in the server log** — the "Abertura web (…)" line (first image, by stage, and everything
  available, with network and decoding), like desktop Ipê's "Abertura (…)"; only modality, counts and times.
- **Client mode**: re-saving the density and calcification SR no longer duplicates the series on the server.

## 0.100.59 — Ipê Web: series in another plane in the dynamic view
- A series in another plane (sagittal, coronal) in a dynamic frame no longer jumps back to the middle when you scroll
  the dynamic after clicking with **Reference lines**: it does not follow scrolling (nor drives the dynamic); it moves
  to the point only on the click.

## 0.100.58 — Ipê Web: dynamic with chosen series, layout and frames; the correlation point
- **Breast dynamic**: **Series…** picks the series used in the analysis (or **Detect automatically**); when the
  server cannot find the phases, the list opens for you to check them.
- Dynamic **layout** (1 × 1 to 3 × 3) and, in each frame, **any phase, subtraction, map or study series** (a series
  outside the dynamic follows by patient position).
- **Subtraction with ◂ ▸** in the frame itself, as in desktop Ipê (the fourth default frame is already the
  subtraction).
- **Correlation**: clicking with **Reference lines** marks the point with a cross in every frame that passes through
  it (like Shift in desktop Ipê); **Esc** clears it.

## 0.100.57 — Automatic density and calcifications, confirm on open, and SR
- Every **mammogram that arrives** (network, PACS, import, upload to the server) has its **density** and **vascular
  calcifications** measured automatically in the background (AI tasks). Nothing is confirmed automatically.
- **When the mammogram is opened** (Ipê and Ipê Web), the density window opens to confirm; then the calcifications.
- **With both confirmed**, the study gets an **SR** with everything, the **images with the calcifications marked**
  and a **summary** table.
- **Mammograms already in the database** are checked once, in the background, after this version starts.
- Preferences ▸ CAD/AI ▸ **Density and calcifications (breast)**.

## 0.100.56 — Case pack (the list opens in the browser)
- **Export case pack** (right-click a list): a folder with the full Ipê Web viewer and the anonymized studies, for
  teaching, congresses or colleagues. Opens with **Abrir casos** on Windows, Mac or Linux (nothing to install) or
  copied to any static file website.
- Each case has the **presentation** (clinical history, series, documents) and the **result** — with **Show the
  result**: diagnosis, report/result, biopsy/pathology, teaching notes, the result series and documents and the
  **annotations** (arrows, measurements, ROIs) on the images.
- **Organize list**: new fields **Report / result** (with **Use the study's report**), **Biopsy / pathology** and
  **Result series**.

## 0.100.55 — Vascular calcifications: four scales; attachments and larger panel in Ipê Web
- **Ipê Web: attach PDFs and images to the study** — drag the files onto the open study (as in desktop Ipê) or use
  **Attach PDF or image…** below the series. They become DICOM inside the study on the server, follow the study's
  routing rules and show up right away. The study's PDFs are listed under **Documents** and open in a new tab.
- **Ipê Web: real monitors** — the Monitors panel no longer always shows 3 windows: with the browser's permission
  (Chrome/Edge, on HTTPS or on the server itself) it detects **all** monitors, with each one's resolution and
  orientation, and you choose what goes on each. Without it, choose how many windows (1 to 8).
- **Ipê Web: Link** now also works in a single window — the viewports scroll together (same plane), with the same
  window/level (same modality, not MG) and zoom.
- The **Vascular calcifications** window (desktop and Ipê Web) also shows the published scales, estimated from what
  the network marked: **Margolies** (0–12: vessels + extent + density, per breast), **CSBI** (0–3), **Loberant** (0–3)
  and **BAC-SS** (Nv + Ov + L, on the MLO). Hover to see how each one works. They are estimates — check the images.
  Studies measured before this version: **Measure again** to get the scales.
- The **Vascular calcifications** panel in Ipê Web opened narrow and cut off the previews, the "Marked" grade and the
  buttons. It now opens large (fitting the screen), the previews grow with it, and it can be **resized by dragging the
  bottom-right corner**; the browser remembers the size. The Breast density panel can be resized too.
- The panel's warnings (implant, spot/magnification views, missing views) are translated.

## 0.100.54 — Updates: GitHub rate limit and "the version does not change"
- **"HTTP Error 403: rate limit exceeded"** when checking for a new version: the GitHub API limits requests per
  internet address (in a clinic, every computer shares one). Ipê now finds the version on the release page, which
  has no such limit, and checks the download against the release's new `SHA256SUMS.txt`.
- **"I install another version and the version does not change"**: on start, Ipê warns when the open copy is older
  than the one the installer registered in another folder (a shortcut to another copy) and offers to open the new
  one; or when the installer ran in this folder but could not replace the files. The installer now waits for Ipê to
  close (including the tray one) before replacing files. The log shows the program folder at each start.

## 0.100.53 — Ipê Web on smaller screens
- The viewer's top bar shows what fits and puts the rest in the **»** button at the end of the bar (a menu with the
  buttons that did not fit). Before, on screens narrower than ~1900 pixels, the buttons on the right (Report, Send,
  CAD/AI, Reading mode…) were hidden, reachable only by scrolling the bar sideways.

## 0.100.52 — Vascular calcifications on every image; mammography window in the browser
- **Vascular calcifications** on **every 2D image** of the exam (repeats, other views, spot compression,
  magnification); in the confirmation window (and in Ipê Web) each view scrolls through its images (◀ ▶ or the
  wheel). Spot and magnification views are shown but not counted in the breast area.
- **Ipê Web**: mammograms keep the file's window (one image's window no longer spreads to the others, not even
  through linked windows); a window set on a tomosynthesis slice applies to the other slices of the series.

## 0.100.51 — Breast vascular calcifications
- **Vessels** button in mammography (and **Vascular calcifications** in Ipê Web): the **SCU-Net** network (Emory, MIT
  license, in the package) marks vascular calcifications on the four views; the window shows the views with the
  marks, the area per breast and a provisional grade suggestion; the physician grades (**absent, mild, moderate or
  marked**), confirms and can send the sentence to the report. Everything is saved in the exam, for validation and
  calibration.
- Only elongated segments (≥ 3 mm) count; the implant is found in the image and its edge is left out (exams with an
  implant get no grade suggestion).

## 0.100.50 — Breast density in Ipê Web
- **Breast density** button in the web viewer (exams with mammography): the NYU network measured on the server on
  the four views, the category with the probabilities, **Confirm** and **Confirm and send to the report** (the
  composition in the browser report's BI-RADS) and **Measure again**. The measurement and the confirmation are the
  same as in desktop Ipê (they go into Measured densities and the agreement). Confirming requires the permission to
  write reports.

## 0.100.49 — Printing through the server
- **DICOM printer shared by the server**, like the DICOM nodes: on the server, the printer gets the *Share with
  clients* box. In the client Ipê it appears in the film composer's Print window as *Name (through the server)*; in
  Ipê Web, in the film Output. Sheets leave from the server, with its IP and AE; the client never gets the address
  or the AE.
- Ipê Web now lists only the shared DICOM printers, without the address (before, it listed all of the server's,
  with AE and IP).

## 0.100.48 — Breast density: NYU network only
- After the reviews, density keeps **only the NYU network**: the % area by Otsu and by fuzzy, far from the
  confirmed categories, are no longer measured or shown (exam window, review queue, Measured densities, CSV and
  agreement). Measuring is faster. What was already saved with them stays in the database.
- The per-image table with the mask (*Per image, with the mask…*) and the queue's *See the % area with the mask…*
  button are gone too.

## 0.100.47 — Updates from the server: one package per system
- **The Mac downloaded the Linux package** when checking for a new version on a central server running Linux: the
  server kept a single package per channel and handed it to any computer. Each channel now keeps one package per
  system (Windows, Linux, macOS Apple chip, macOS Intel, from the package name) and each computer only gets its
  own; publishing one does not remove the others. With no package for the system, nothing is downloaded and the
  notice offers GitHub.
- With a server that is still older, the client checks the package name and does not download another system's.
- On the Mac, the `.dmg` from the server installs like the GitHub one (replaces the app and reopens it).
- The *Updates from the central server* window shows what is published for each system.

## 0.100.46 — Measured densities; the NYU network ships in the package
- **Measured densities** (Reports ▸ Breast density: measurements and confirmations…, and in the Density button): one
  row per measured exam, with the NYU network, the % area by Otsu and by fuzzy, the confirmed category, who confirmed
  it and when. Filters by period and status (not confirmed, same as the network, different from the network), each
  method's agreement with the confirmations, double-click to open the exam, and CSV.
- **The NYU network ships in the package** (Windows, Linux and macOS): before, the package did not include the model
  file, and the network did not run ("did not run") unless it was copied by hand. BSD-2 license, with the attribution
  in `modelos/LEIAME.md`.
- Density and the review queue **left the File menu**: they live in the Density button.

## 0.100.45 — Server nodes in the client's PACS window
- **The node shared by the server did not appear in the client** when the first request to the server failed (the
  list stayed empty until switching location). Now the list is requested again every time the PACS window opens,
  the failure is not kept, and the list says why when it is empty (the server shares no node, or did not answer).
- **Server node 1 was mistaken for "All query nodes"** in the client's PACS window. Fixed.
- With a server node chosen, the **As** field disappears: the server queries and retrieves, with its own AE, and the
  exam goes to the server's database (the window says so).
- In the node setup, the *Visible to* tip explains it is for the program's own users; for clients, *Share with
  clients* is what counts.
- **Density**: when the exam cannot be saved (central server on an older version), the measurement still shows,
  with a warning to update the server.

## 0.100.44 — The Density button
- **Density button** on mammography exams (outside the AI list): *Measure in the background* (measures the four
  views and saves them in the exam, without opening a window) and *Measure and review* (shows what was already
  measured or measures now). The **NYU network** comes first, with the probability of each category; the **% area by
  Otsu and by fuzzy** stays below, for now. The network's category comes preselected; you confirm or change it, and
  *Confirm and send to the report* puts the composition in the BI-RADS report. Everything is saved in the exam, with
  who confirmed it and when.
- The review queue uses the measurement already saved in the exam and also shows fuzzy; the answer in the queue
  counts as the exam's confirmation. The CSV gained the fuzzy columns.

## 0.100.43 — Breast density review
- **Review density (exam queue)**: in *File*, on the mammography bar and in the AI button ▸ Density. Build the queue
  by period, and each mammogram opens in the viewer with the program's two suggestions (NYU network and % area). You
  confirm or correct with one key (A–D or 1–4; N = not assessable) and the next exam opens. In part of the exams
  (10%, adjustable) the suggestion only appears after your answer, as a control. Below, each method's agreement with
  you (weighted kappa, exact agreement, dense × non-dense), and the CSV with everything. The review is stored in the
  database, one per exam and reviewer.
- **Density in the AI button list** for mammography exams: measure on the images on screen and the review queue.

## 0.100.42 — Code organization, part three (no change in use)
- **The image viewport and the main window were split too**, with the same function names. `viewport.py` (3,900
  lines) is down to 1,200; the rest went to viewport drawing, mouse and keyboard, menus and mammography.
  `main_window.py` (4,200) is down to 2,900; the rest went to the Prints tab, databases and server, the ultrasound
  automatic film and attached documents. Nothing changes on screen; the test that checks that no function is hidden by
  another now also covers these two.

## 0.100.41 — Code organization, part two (no change in use)
- **The viewer was split into four more files**, with the same function names: MPR and planes (`mpr_aba.py`),
  fusion and PET reading (`fusao_aba.py`), mammography and step protocols (`mamografia_aba.py`), and the AI tools and
  Structures (`ia_aba.py`). `viewer_tab.py` went from 6,600 lines (in 0.100.38) to 3,000. Nothing changes on screen;
  the test that checks that no function is hidden by another with the same name now looks at every part.

## 0.100.40 — Annotation text size on the toolbar; the brush opens Structures
- **Larger or smaller annotation text without going to settings**: in the **Annot.** button's arrow, *Larger text*,
  *Smaller text* (in 10% steps, from 60 to 250%) and *Normal text size*, for the corner text (patient, series, window,
  FOV), in every window. The menu shows the size in use, and the three actions can get keys in the shortcuts.
- **The brush opens the Structures panel by itself**: before, painting without the panel open told you to look for a
  "3D ▸ Structures" menu that did not exist under that name. Now the panel opens on the viewport's series and the
  stroke already paints into a new structure. On a viewport without a slice series (mammography, X-ray), the status
  bar says why it does not paint.

## 0.100.39 — Code organization (no change in use)
- **The viewer toolbar got its own file** (`ui/viewer/barra.py`). `viewer_tab.py` had 6,600 lines; the toolbar, the
  per-modality buttons, the AI button, the mouse buttons and the annotation level (about 1,400 lines) moved there,
  with the same names. Nothing changes on screen; a new test checks that no toolbar method is hidden by another one
  with the same name.

## 0.100.38 — Faster opening and downloading (Ipê, client mode and Ipê Web)
- **Client-mode download ~3× faster** (720 CT slices: from 2.9 s to 0.8 s as measured): the server sends each
  image's database fields along with it, and the client writes the file straight into place and the database in
  batches, without re-reading or writing twice. The **first image** arrives sooner: one sample of every series comes
  in a single request.
- **The connection to the server stays open** between requests (before, a new connection for every call).
- **Server ~4× lighter per image for Ipê Web** (from 220 to 930 images/s as measured): permissions and "who can see
  this study" are kept for a few seconds (a change made on the server applies at once); an image whose transfer copy
  is ready is served without opening the original; series metadata is kept on disk and prepared for recent studies.
- **Small server responses no longer wait**: on an open connection (the browser), every small response waited for
  the network acknowledgement — 40 ms on Linux, up to 200 ms with a Windows client.
- **Opening from the local database**: JPEG-LS and HTJ2K decoded in parallel without blocking the screen (MRI: from
  1.1–1.3 s to 0.4–0.6 s); **mammography** with the views decoded together and nipple alignment ~15× faster (from
  2.2 s to 0.7–0.8 s on two cores).
- **Import ~2× faster** (database writes in batches).

## 0.100.37 — PACS through the server (client and Ipê Web), AI button and diffusion in every MRI
- **Search and download from the PACS through the central server.** On the server, each query node can be marked
  *Share with clients*. The Ipê client now sees that node in the PACS search (and in the priors search) as *Name
  (through the server)*: the server talks to the PACS, with its own AE title and password, and the downloaded study
  goes **into the server's database**, in the requester's database. Progress shows in the client's queue; cancelling
  there cancels on the server.
- **Ipê Web: Search the PACS…** on the exam list, with the same shared nodes: search, **Download** (to the server's
  database), download progress and **Open the exam** when done. Searching requires the query permission;
  downloading, the retrieve permission; everything goes to the access log.
- **AI button in the viewer:** the AI tools leave the toolbar and live in a single list, like the measurements list,
  with the ones that apply to the study; at the end, findings to review, AI tasks and the other AIs. One button per AI
  can be restored at the end of the same list.
- **Diffusion in every MRI:** the Diffusion button appears in any MRI, even when the series description doesn't say
  DWI (it also recognizes RESOLVE, ZOOMit, IVIM, SS-EPI and EP2D).

## 0.100.36 — PostgreSQL is the only database
- **Ipê's database is now always the PostgreSQL bundled with Ipê** (nothing to install). SQLite is gone: on the first
  opening after the upgrade, the old database is moved into PostgreSQL with a progress window (only once; a few
  minutes for a large database), with every table's row count verified. The old file is kept as
  `dicomviewer.sqlite.migrado` in the same folder. This applies to the main database, to the other locations
  (external drive, other folder: each with PostgreSQL inside its own folder) and to the client-mode cache.
- Your own PostgreSQL server is still an option for the main database. The *Database server* window and the command
  line lose the SQLite option; the Copy button (and `--copiar`) copies the database in use to the chosen one.
- The password of Ipê's PostgreSQL is now kept with the data (each folder with its own).
- Fixed: with a space in the data folder path (on macOS the default folder has one, "Application Support") Ipê's
  PostgreSQL did not start.
- Empty values that SQLite accepted in required fields (in databases from old versions) get a default value during
  the migration.

## 0.100.35 — PostgreSQL that comes with Ipê
- **No need to install PostgreSQL separately anymore**: Ipê ships PostgreSQL 16 inside the package (Windows, macOS
  and Linux). In Settings ▸ Database ▸ Database server, the *PostgreSQL that comes with Ipê* option: it starts by
  itself when Ipê or the central server opens, keeps its data in the data folder and stops when the last Ipê program
  closes. It only accepts connections from this computer, with a password created and stored by Ipê. The Copy button
  moves the current database to it. Command line: `ipe banco embutido --copiar`.
- The package is about 35 MB larger.

## 0.100.34 — Main database on PostgreSQL
- The main database can live on a **PostgreSQL** server (free; Windows, macOS, Linux or cloud), for a central server
  with many workstations or a server in the cloud. **Settings ▸ Database ▸ Database server**: host, port, database,
  user and password (encrypted), test the connection and **copy the current database** from SQLite to it, with each
  table's count checked. SQLite remains the default; the images stay in the data folder.
- Command line: `ipe banco status | postgres … [--copiar] | sqlite`; the `IPE_DATABASE_URL` variable for scripted
  servers.
- The whole test suite now also runs against a real PostgreSQL.

## 0.100.33 — Segment from a box (MedSAM2) could not build the model
- **Segment from a box (MedSAM2)** stopped with "Cannot find primary config 'configs/sam2.1_hiera_t512.yaml'": the
  MedSAM2 package is installed without the model configuration file. Ipê now ships that file and puts it in place
  when it is missing — **no need to reinstall** the extra models. The installation now also checks the model
  configuration, not only that the package exists.

## 0.100.32 — macOS: Mac keys, system links with aliases, self-installing update and package in the release; PET/CT prepared session
- **Mac keys:** shortcuts already worked with ⌘ (Qt swaps them); now the texts too — tooltips, menus and messages
  show ⌘ and ⌥ instead of Ctrl and Alt.
- **Links:** on macOS, `ipe://` and `dicomviewer://` open Ipê (or go to the one already open).
- **Link aliases** (all systems): in Network ▸ External call, other link names that open Ipê, such as `osirix` or
  `horos`. Links in the OsiriX format (`osirix://?methodName=displayStudy&StudyInstanceUID=…`) are understood;
  `downloadURL` is refused.
- **Update on macOS:** Check for updates downloads the `.dmg` for the right architecture (it used to offer the Linux
  package), replaces the application and opens it again. Where it cannot be replaced automatically, the `.dmg`
  opens so you can replace it by hand.
- The macOS packages (Apple silicon and Intel) are now built together with the release.
- **PET/CT — prepared session:** together with the tumour burden (on arrival or with the Burden button) the liver
  and mediastinum references (PERCIST/Deauville) and the registration with the previous PET/CT are stored; the
  prepared study opens in PET Reading. Anything done by hand is not replaced. Options in Settings ▸ CAD/AI.
- Registration between studies: a volume too small for the first resolution no longer breaks the registration.

## 0.100.31 — macOS: checking for updates (and all HTTPS) works again
- In the macOS package, **Check for updates** failed with "certificate verify failed": the program could not find
  the certificate authorities. The same applied to downloading AI models, DICOMweb over HTTPS and the AI report.
  Where the system does not provide the certificates, Ipê now uses Mozilla's list (certifi). Windows is unchanged.

## 0.100.30 — macOS: clicking the menu bar icon no longer closes the program
- On macOS 27, clicking the Ipê icon in the menu bar (next to the clock) closed the program — a Qt defect with that
  system. On the Mac, Ipê no longer adds that icon: the Dock does the same job. Windows and Linux are unchanged.

## 0.100.29 — The program no longer closes by itself on an unusual compressed file
- When opening a study, Ipê could **close by itself** (seen on macOS): the GDCM decoder ends the whole process when
  the DICOM header does not match the compressed image (rows, columns, colour). GDCM was removed; JPEG, JPEG 2000
  and JPEG-LS are handled by pylibjpeg, CharLS and Pillow, which return an error the program handles — the faulty
  image shows as an error and the rest of the study opens. Applies to Windows, Linux and macOS.
- In the installed program, the last message of a library before a crash also goes to `queda.log`.

## 0.100.28 — macOS: the keyboard reaches the program
- In the macOS test package typing did not work (for example, the server address): the app was flagged as
  "background only", with no Dock icon. Fixed; Ipê now shows in the Dock and receives the keyboard.

## 0.100.27 — AI installation in a window, with progress and errors
- **Install segmentation** and **Install the extra models** run in an Ipê window: current step, elapsed time, the
  whole output with errors in red and, at the end, a verified verdict (installed, with errors, or not installed).
  Copy all, Save and a record in `instalacao_ia.log`. It does not block the program.
- When the program closes by itself because of a library error, a trace is left in `queda.log`, in the logs folder.

## 0.100.26 — Spinal cord and canal: area and compression per level (TotalSpineSeg)
- **Spinal cord** button on spine MRI: segments the cord, canal, discs and vertebrae and measures at each disc, in
  the plane perpendicular to the cord, the area, AP, transverse, compression ratio, canal, MSCC and MCC. Each level
  is a finding to review, with a sentence for the report. Also in the browser AI tab.
- It is an extra model (TotalSpineSeg), installed in its own environment so TotalSegmentator is not touched:
  Settings ▸ CAD/AI ▸ Install the extra models. It needs about 8 GB of free memory.

## 0.100.25 — White matter lesions on FLAIR (FLAMeS)
- **WM lesions** button on head MRI: marks the hyperintense lesions on FLAIR and gives the count, total volume and
  count per region (periventricular, juxtacortical, infratentorial, deep), compared with the previous study. A
  finding to review, a sentence for the report and the lesions coloured by region. Also in the browser AI tab.
- It is an extra model (FLAMeS, 2.4 GB): install it in Settings ▸ CAD/AI ▸ Install the extra models.
- BraTS and autoPET: the mask now shows in the study right after the run, without reopening it.

## 0.100.24 — macOS: test package
- First Ipê package for **macOS** (Ipe.app in a .dmg, for Apple silicon and for Intel), built separately and not in
  the release yet. Not signed by Apple: on first launch, right-click ▸ Open.
- On the Mac, the segmentation installer opens in Terminal and uses the Application Support folder.

## 0.100.23 — Synthetic 1 mm T1 (SynthSR)
- **Indices ▸ Create a synthetic 1 mm T1 from this series (AI, SynthSR)…**: a 2D head series (any contrast and
  thickness) becomes an isotropic 1 mm T1 series in the same patient position, for MPR, guided measurements (MRPI)
  and the automatic indices in studies without a 3D T1. Also in the browser AI tab and in Settings ▸ CAD/AI.
- It is a **synthetic image**: meant for measuring anatomy, not for looking for lesions (the program warns and
  writes it in the header). It stays on this computer only.
- No TensorFlow: the SynthSR network was rewritten in PyTorch and reads the original weights (53 MB, downloaded once).

## 0.100.22 — Linux: installing segmentation on an older system
- The segmentation installer looks for **Python 3.10 or newer** (Ubuntu 20.04 ships 3.8, and pip could not find
  TotalSegmentator); if there is none, it downloads its own Python without touching the system one. An environment
  built with an old Python is rebuilt.
- In the Linux package, the **installer terminal did not open** (gnome-terminal: "undefined symbol"): external
  programs no longer inherit Ipê's libraries.

## 0.100.21 — Browser: reference line and dragging between windows
- With linked windows, the slice of one window shows in the others as a (dashed) **reference line**, on viewports of
  another plane of the same study.
- **Drag a series** from one window's strip and drop it on a viewport of another window, even from another study.

## 0.100.20 — Browser: list with quick filters and preview; linked windows
- **List**: one-click filters (period, modality, report and AI status), AI and report badges on each study, and a
  **preview** of the selected study on the right (series, AI, report, priors) before opening it.
- **Linked windows**: scrolling, window/level and zoom in one viewer window follow in the others (in the prior
  study, by the same millimetres).

## 0.100.19 — Browser: user-chosen appearance, reading mode and monitor setup
- **Appearance**: series on the left, at the bottom or at the top; buttons at the top or in a left column; **reading
  mode** (images only, F key). The right panel starts collapsed. Saved in the browser.
- **Monitors**: a setup saved in the browser, as in Ipê — the order of the windows, what each one shows (the study or
  the prior study), and each one's layout and monitor.

## 0.100.18 — Browser: multiple windows (one per monitor), phone and tablet
- **Viewer windows**: the list in one window and studies in 1, 2 or 3 separate windows, one per monitor, for any study.
  The windows stay open waiting for the next study and remember their position; in mammography the 2nd window is the
  protocol's second screen.
- **Phone and tablet**: list as cards, one image at a time, panels as drawers, scrolling toolbar; one finger does the
  toolbar function (scroll slices), two fingers zoom and pan.
- **Login on phones**: after signing in it went back to the login page. The session now lives in the tab (it survives
  the reloads phones do on their own), the keyboard no longer capitalises the user name, and an image-engine failure no
  longer blocks sign-in. Browser errors now go to the server log.

## 0.100.17 — Mammography in the browser: the same zoom across the stack
- When scrolling to another image of the view (another 2D, the tomo), the zoom did not follow, and scrolling back did
  not restore the opening zoom. The browser was not reading the mammography pixel size (ImagerPixelSpacing; functional
  groups in tomo) and re-measured the framing at every change, accumulating error. The server now provides the pixel
  size and the step's opening framing (or your manual zoom) is applied to every image, as if they were stacked.
- GitHub publishing: actions updated (Node 24) and the build only starts once the new code has arrived.

## 0.100.16 — Browser: review AI findings
- **Findings to review** in the browser's AI tab (emphysema, nodules, Genant, calcium, aorta, PET tumour burden, body
  composition): Go to, Confirm, Correct the numbers, Discard, Back to suggested and **Send to report** (only confirmed
  and corrected ones). The same list as in Ipê; it needs the permission to write reports.
- "Go to" and the browser's reference lines find the right slice even while the series is still arriving.

## 0.100.15 — Browser: Close, the search comes back, AI in the same session
- With a study open, the top-corner button is **Close**; on the list it is still **Sign out**.
- **The search comes back**: closing the study returns to the list with the search and filters you had, with the
  study you had open highlighted.
- **AI in the same session**: when an AI task finishes, the new series join the strip and the SEG joins the menu (and
  is shown if none was chosen), without closing and reopening the study.

## 0.100.14 — AI visible in the browser; AI badge on thumbnails
- **Browser:** the **spine levels** and **lymph node levels** requested from the AI tab did not show (the overlay said
  "No CAD/AI in this study"). The names now appear on any series and plane, MPR included, as in Ipê, as soon as the
  task finishes.
- **Browser overlay:** a **CAD/AI (findings, segmentations, levels)** item turns only the AI on and off, remembered
  from one study to the next.
- **AI badge** on series thumbnails (Ipê and browser): on series that are an AI result or were analysed by one, with
  the tools in the tooltip.

## 0.100.13 — Installing segmentation: downloaded Python and language
- **The segmentation installer failed** with "os error 448 (untrusted mount point)" on some Windows machines: uv
  creates a folder shortcut to the Python 3.12 it downloads, and Windows blocks that shortcut. The environment is now
  created straight from the real Python (the shortcut is removed); a Python already downloaded is reused.
- The installer speaks **Ipê's language** (English, Spanish or Portuguese), and the "Install segmentation" question
  and other messages built from parts are now translated.
- The Windows package was missing some AI tools (emphysema, Genant, aorta…) that are imported by name, so the web AI
  tab came up empty with an error. They are all included now, and one faulty tool no longer breaks the list.

## 0.100.12 — Web viewer: AI tab
- Browser CAD/AI is now the **AI** tab of the right panel, like the film tab: every Ipê AI tool (those suitable for
  the study first, the others with the reason), the series for each (the suggested one or the active viewport's) and
  **Run**; at the top of the tab, the study's tasks with progress and **Cancel**. The toolbar button and **AI** in the
  footer open the tab.

## 0.100.11 — Web viewer: build the film and print
- **Film** tab in the browser: adjusted viewports (window, zoom, pan, rotation) go into the film (the viewport, all
  or the series every N); the preview is drawn by the server with Ipê's composer code; edit, reorder and remove
  cells; grid, paper, landscape, texts, header, anonymize.
- **Print**: download the PDF, print on the browser user's computer, on the server's printers, on DICOM printers and
  on Ipê's print destinations. Counts in the films panel. Only with print permission.
- The headless server (`ipe server`) now uses Qt widgets (offscreen) to draw the sheets.

## 0.100.10 — Web viewer: CAD/AI from the browser
- **CAD/AI in this exam** in the browser: Ipê's AI tools that fit the exam, with the suggested series (or the
  viewport's), running in the server's AI queue. **AI** in the footer shows the exam's tasks (requested and
  automatic) with step and time, and cancels yours; when done, **Reload the exam** brings the new series.
- New permission **Request CAD/AI manually** (by default: administrator and physician).

## 0.100.9 — Web viewer: send to a DICOM destination
- **Send to a DICOM destination** from the browser: the exam, the checked series or the active viewport's image, to
  the server's nodes, through the server's send queue (the same as Ipê's). Optionally along with the measurements
  (GSPS) and key images (KO). **Sends** in the footer shows progress and cancels. Only for users with send
  permission.

## 0.100.8 — PET by edge (gradient); resume the session; motion in the web dynamic
- **PET: edge by gradient (like PET Edge)** in 3D Segment: the contour sits where the signal falls fastest, with
  partial-volume correction using the PET resolution (measured on the lesion itself when it is large; the *PET
  resolution (FWHM)* field for small ones). On test spheres, ±15% of the true volume from 1.3 cm, against twice the
  error or more for 41% in small lesions. Warns when the lesion is near the resolution limit.
- **Resume the session**: Ipê records the open exams and saves the analysis state every 2 minutes; after a crash, it
  offers to reopen what was open, as it was (Settings ▸ Viewer ▸ Analysis state on open: ask, reopen without asking
  or do not reopen).
- **Web viewer — motion correction in the breast dynamic**: translation or rigid, with Ipê's computation done on the
  server; maps, curves, subtractions and the phase that moved come out corrected.

## 0.100.7 — Breast MRI: fibroglandular tissue and background enhancement; end of reading sends to the PACS
- **Fibroglandular and enhancement…** (breast dynamic panel): separates fibroglandular tissue from fat on the
  non-fat-saturated T1 (or on Dixon, or on the pre-contrast) and gives, for each breast, the percentage and the
  volume; with the dynamic open, the median FGT enhancement in the first phase and how much of it enhances more than
  20%. Removes skin, muscle and lateral chest wall, corrects the coil gradient and leaves an implant out. **Copy
  sentences** for the report and **Save the mask (SEG)** to check it. It returns numbers, not a category: the category
  is the physician's call.
- **End of reading** (Settings ▸ Reports): when the report is signed, the key-image KO, the measurement GSPS, the
  report of this signature (PDF and SR) and Ipê's series go to the chosen PACS on their own, through the send queue —
  also when the report is signed in the browser. Hidden series, local copies and other devices' series are not sent.

## 0.100.6 — Linux: .deb package and install.sh in the portable
- **`.deb` package** in the release (`Ipe-<version>-linux-amd64.deb`, package `ipe-viewer`): `sudo apt install ./…deb`
  installs into `/opt/ipe`, with the `ipe-viewer` command, the icon and the **Ipê** entry in the applications menu;
  `apt` pulls in any missing window libraries. `sudo apt remove ipe-viewer` removes it.
- **`install.sh` in the portable**: installs for your user, without administrator rights (program, `ipe-viewer`
  command, menu entry and icon); `--system` installs for all users into `/opt/ipe`; `--uninstall` removes it. Running
  the new version's script updates.
- Installing, updating or removing never touches the studies, the database or the settings. The name is
  `ipe-viewer` because `ipe` is already another program in the distributions.

## 0.100.5 — web viewer: double-click maximizes; "Sign out" goes back to the list
- **Double-click** a viewport to maximize it to 1×1; double-click again to go back to the previous layout, each
  viewport as it was (slice, zoom, window). On a measurement, the double-click still belongs to the measurement.
- **Sign out** (Sair): with a study open, it closes the study and goes back to the study list; on the list, it signs
  out of Ipê Web.
- Closing or reloading the tab with a study open asks for confirmation.

## 0.100.4 — web viewer: magnifier and aligned stack in mammography; report with BI-RADS, PDF/SR and active recall
- **Mammography**: scrolling from the 2D image to the tomosynthesis of the same view keeps the same scale in mm and
  the chest wall in the same place (the tomo has another size and spacing; before, the breast changed size and moved).
  It also holds after a manual zoom.
- **Magnifier**: holding the button shows the image's own pixels magnified around the cursor, with the viewport's
  window; the wheel changes the magnification (1.5× to 8×). Button in the mammography bar and tool in "Zoom and
  magnifier".
- **Report in the browser**: Ipê's **BI-RADS®** form (composition, findings, category per breast, recommendation),
  with the same sentences in the text; **Download PDF** (Ipê's PDF, with header and signature); on signing, the
  **PDF** and the **SR** saved into the study and the **active recall** (BI-RADS 0 and 3), with the patient's open
  requests at the top of the report.
- The windowless server (`ipe server`) starts the Qt GUI offscreen, to generate the PDF.

## 0.100.3 — web viewer: the mouse buttons obey again
- **Fixed**: after changing a button's function (for example, window/level on the right button, which used to be
  zoom), the mouse kept doing the old function — Cornerstone3D added the new button to the old ones and, when a
  function was removed, only released the left button. Now every change leaves exactly the chosen function on each
  button.
- **Fixed**: a measurement started with a single click (the ruler also draws as "click, move, click") left every
  tool frozen until the line was finished. Now clicking another viewport, changing tools or pressing Esc discards the
  half-drawn line, and it is not saved.

## 0.100.2 — web viewer: overlay, reference lines, adjustable PET, breast dynamics and mammography as in Ipê
- **Overlay**: the new icon turns on and off at once the CAD/AI (SR), annotations from another system (GSPS),
  RTSTRUCT contours, corner texts, measurements and reference lines; its arrow picks item by item, and a hidden type
  stays hidden in the next studies. The chosen SEG also shows on slice viewports.
- **Reference lines on slices**: the plane of the active viewport shows as a line on the others (the axial on the
  scout…); with the Reference lines tool, clicking a viewport takes the others to the slice of that point.
- **PET**: SUV window by mouse drag (top and floor, on every viewport of the same PET; Shift on the fusion adjusts
  the CT) and the **arrangement** chosen in the PET tab — the grid and what each viewport shows (CT + PET, CT, PET,
  PET MIP) with its plane —, remembered for the next PET/CT.
- **Breast dynamics**: the **curve under the cursor** (3×3, as in Ipê) and the curve of a point (pixel value); on each
  viewport label, ◂ ▸ change the phase and the menu picks the phase, the **subtraction** of any phase, the
  **landscape** (anatomy added back) and the **color**; the bar picks the color of the map over the phase.
- **Mammography**: each viewport is the stack of its view, as in Ipê — the wheel goes through the 2D images of the
  same breast and view and then through the tomosynthesis slices.
- **Study list**: clicking a column title sorts it (▲/▼), and the choice is remembered.

## 0.100.1 — central server client: the download no longer stops when the exam opens
- **The download stopped right after the exam opened**: when the first images took more than 0.4 s (a real
  network), closing the "Downloading the first images…" notice was read as "Cancel" — only the series already
  arriving finished, and the others stayed with one image. Now only the Cancel button stops the download.
- **Network signal** in the client's status bar: bars (like a phone's), round trip in ms and throughput in Mbit/s
  to the server. Measured when the program opens and on every exam opened (then only the round trip; throughput
  comes from the download itself); click to measure again.
- A failing series is no longer silent: the status bar says how many images are missing and why.
- The client sends to the server's access log its version at login and, at the end of each download, how many
  images arrived, how long it took, what is missing (per series) and the errors — it can be checked from the server.
- Exam comments show again in the client (the server was answering with an error).

## 0.100.0 — central server client: how much of each series arrived, and less data on the network
- The strip shows, for each series, how many images have arrived (*34/120 im*) with a bar, and ⬇ on the one
  arriving; the viewport shows **⬇ 34/120** until its series finishes; the status bar gains the percentage.
- Putting a series in a viewport moves it to the front of the download.
- Two series download at once, and importing into the database runs on a separate thread (the network no longer
  stops while a batch enters the database).
- **Lossless HTJ2K on the network**: the server sends the client a transfer copy (checked pixel by pixel; the
  archive does not change), 2 to 4× less data. Copies for exams from the last 14 days are prepared in the
  background; an image without a ready copy goes as is. The client decodes with OpenJPH (imagecodecs, ~1 ms per CT
  slice). Settings ▸ Network ▸ Central server turns it on and off.
- Sending to a DICOM node that does not accept the file's syntax (HTJ2K, JPEG-LS) now goes uncompressed.
- Web viewer: changing the layout or step while an image was loading sometimes broke the page; and the site bundle
  no longer depends on module order (a load error that showed up when the code changed).
- Measured on a 720-image exam with copies ready: on a ~100 Mbit/s network, 4.9 s with HTJ2K vs 16.8 s without;
  on 1 Gbit/s, 2.6 s vs 2.9 s.

## 0.99.99 — web viewer: the next series start right away
- The browser requests the metadata of all series together (three at a time) instead of one after the other;
  frames are queued in strip order as soon as each series arrives.
- The server reads headers in parallel, keeps the response (reopening is instant; it changes if the file changes)
  and reads the whole exam as soon as the first series is requested.
- The series' transfer copies (HTJ2K) are made by a single worker, queued, and wait while frames are being
  requested — before, each opened series competed for the CPU with the images the browser was waiting for.
- In a test exam with 6 series of 120 slices, the last series started downloading at 12.7 s; now at 3.3 s.

## 0.99.98 — web viewer: mammography with one and two screens, breast dynamic study and report
- **Mammography** in the Ipê protocol: steps (4 views, CC, MLO, current × prior…), the image of each viewport and
  the prior exam by the same rules, breasts back to back (mirrored when needed), the breast framed without the air,
  chest wall against the edge, same zoom and nipples at the same height; double-click enlarges; tomosynthesis per
  viewport.
- **Two screens**: a second window (on the other monitor when the browser allows) with the other half of the step,
  without asking for the password; both change step together.
- **Breast dynamic study**: phases found as in Ipê; kinetic map, SER, MSI, PEI, initial enhancement, subtraction,
  TTP and temporal MIP/mean **computed in the browser** with Ipê's formulas; a map (computed or already saved by
  Ipê) over the phase; **time-intensity curves** of the ROIs with the class, SER and descriptors.
- **Report in the browser**, in the same record as Ipê: suggested template with automatic fields, reviewed AI
  findings at the cursor, draft (with autosave), sign and release, amend, and the "who is reporting" lock (read only
  or take over; the server refuses saving by whoever does not hold the lock).

## 0.99.97 — web viewer: new interface (Weasis style)
- **Icon toolbar** and **each mouse button with its own function, as in Ipê**: clicking an icon with the left,
  middle or right button gives the function to that button; the mark under the icon (left, middle, right) shows
  which. The choice is remembered.
- **Right-click menu** on the image (click and release; click and hold does the button's function): window, zoom,
  rotate and flip, plane, mouse button functions, series, viewports and cine, delete measurements, reset; on a
  measurement, copy the value and delete it.
- **Collapsible panels**: series and prior studies on the left; **Image**, **Measurements**, **DICOM** (tags with a
  filter) and **PET** tabs on the right. Layout from 1×1 to 4×4 on a grid, and a footer with loading and button
  functions.

## 0.99.96 — web viewer: faster loading
- Images go to the browser as **lossless HTJ2K** (a transport copy checked pixel by pixel and cached; the archive does
  not change): 2 to 5 times fewer bytes on a CT, fast decoding and **progressive loading**.
- **Interleaved volume** (MPR appears early and fills in), **browser cache** with revalidation (reopening barely uses
  the network), decoding on all cores but one, and compressed metadata.
- **Loading** (toolbar): MB over the network, MB/s, decoding time per image, format and what came from the cache.

## 0.99.95 — web viewer: drag series and available images
- **Drag a series** from the strip onto any web viewer viewport (clicking still puts it in the active viewport).
- **Available images**: when the exam opens, the browser downloads the series in the background (those in the
  viewports first); each thumbnail shows the percentage ready and the top of the screen the exam total. With memory
  full, preloading stops.

## 0.99.94 — web viewer: PET/CT (phase 4)
- **PET/CT** in the web viewer: fusion (CT + PET), inverted greyscale PET and the PET MIP, with the axial views moving
  together and a click on the MIP taking the slices to the brightest point.
- PET arrives **in SUV using Ipê's calculation** (weight, dose and times); the ROI and pixel value on PET show SUVmax
  and SUVmean as in Ipê.
- **Fusion colour** with Ipê's tables, **opacity** and **top of the SUV window**; below 8% of the top is not painted.
- **Maximum SUV near the cursor** (3 cm sphere) takes the slices to the hottest voxel.
- The exam's **segmentations (SEG)** — tumour burden, organs, AI lesions — as masks with Ipê's colours.

## 0.99.93 — web viewer: measurements in the database and ultrasound calibration (phase 3)
- **Measurements in the web viewer**: ruler, angle, Cobb, elliptical, rectangular and freehand ROI, pixel, arrow and
  calibration. The number is Ipê's (same scale, same ROI rule, same text).
- Measurements are stored **in the server database**, in Ipê's format, with who measured: what is measured in the
  browser shows up in Ipê and vice versa. Moving an end updates it; clicking the measurement and **Delete
  measurement** deletes it.
- **Ultrasound**: distance uses the device's calibrated region (crossing two regions stays in pixels); manual
  **calibration** applies to that image (in other modalities, to the series).
- Fix: when changing the viewport grid, the image could appear tiny in a corner.

## 0.99.92 — web viewer: MPR, oblique and MIP (phase 2)
- Each web viewer viewport gained **A, C, S, MIP and Original** at the top: changes the plane with one click,
  reconstructing the series in the browser.
- **MPR** (toolbar): axial, coronal, sagittal and the rotating MIP, with reference lines — dragging the centre takes
  the planes to the point; rotating a line makes the obliques.
- **Two-point oblique**, **thickness** (3 to 20 mm as MIP, MinIP or average) and **rotating MIP** (button or mouse
  wheel); clicking the MIP takes the slices to the brightest point.
- A series that cannot form a volume stays as slices, with the reason; volumes over 1.5 GB are not built.

## 0.99.91 — web viewer in the central server (phase 1)
- The central server includes a **browser viewer** at `http(s)://server:8043/web/` (Chrome or Edge), with the same
  Ipê login: exam list with search and filters, series strip with thumbnails, 1×1 to 2×3 viewports, window, pan,
  zoom, scrolling, cine, invert and the Ipê window presets. Built with Cornerstone3D.
- Images go as they are stored: JPEG-LS, JPEG 2000 and JPEG are decoded in the browser; mammography uses the
  device window (including GE's sigmoid).
- Nothing about the patient is stored in the browser; each opening goes into the access log. The address is shown
  in Settings ▸ Network ▸ Central server.
- On the server: DICOMweb metadata and frames (WADO-RS), series thumbnail and security headers.

## 0.99.90 — aortic diameter per segment
- **Aorta** (**Aorta** button, or Applications ▸ Aorta) on chest or abdominal CT, with or without contrast:
  TotalSegmentator finds the aorta and the landmarks; the program traces the centreline and measures, in planes
  perpendicular to it every 2 mm, the maximum and the perpendicular diameter. You get the largest of each segment —
  root, ascending, arch, descending thoracic, suprarenal and infrarenal abdominal —, outer wall to outer wall, with
  the reference as text (ACC/AHA 2022; infrarenal aneurysm ≥ 30 mm and the ACR 2013 follow-up). One finding per
  segment and a SEG with one colour per segment.

## 0.99.89 — coronary calcium score (Agatston)
- **Coronary calcium** (**Calcium** button, or Applications ▸ Coronary calcium) on non-contrast CT: TotalSegmentator
  finds the heart, the aorta and the bones; around the heart, calcium ≥ 130 HU is scored by Agatston slice by slice
  (thin slices summed into 3 mm slabs), with the volume and the suggested vessel of each lesion (LM, LAD, LCX, RCA).
  You get the total, **CAC-DRS** and the SCCT/STR category; the aorta and what lies inside the heart (valve, mitral
  annulus) are reported separately. One finding per vessel: correcting or discarding it changes the report total.
  With contrast the score is not measured.
- Fix: the PET tumour-burden SEG (0.99.88) did not show up in the tab by itself after the calculation and was not
  treated as a local series.

## 0.99.88 — PET: tumour burden (FDG, PSMA, DOTA), PET reading and glucose-corrected SUV
- **PET tumour burden** (**Burden** button, or Applications ▸ Tumour burden): TotalSegmentator finds the organs on
  the PET/CT's CT; on the PET, the foci above the tracer threshold (FDG: PERCIST; PSMA: SUV 3; DOTA: liver) outside
  physiologic uptake become findings, with volume, SUVmax/mean/peak, TLG and region (prostate, bone, pelvic or
  extrapelvic node, viscera). Total MTV and TLG; in PSMA, **miTNM** (PROMISE) and each focus's **miPSMA** score.
  Discarding a focus in Findings removes it from the report total. The mask is saved as a SEG over the PET.
- **PET reading** (Fusion button): fusion, PET and rotating MIP in three viewports; clicking a focus on the MIP
  brings the slices to it. **Go to the SUV maximum near the cursor (3 cm)**.
- **Blood glucose** in the PET… window: stored with the exam, checked by Q.Check (warning above 200 mg/dL), and PET
  measurements also show SUVglu (SUV × glucose ÷ 100).

## 0.99.87 — user guide with screenshots of the program
- The PDF guide gained 19 figures: database, viewer with the AI segmentation, toolbar, layout, measurements, MPR,
  3D (PET MIP), mammography and tomosynthesis, breast MR and the dynamic window, priors, PET/CT fusion, spine
  levels, Structures, export and the settings (toolbar, network, central server).
- The screens use real anonymized exams (EXEMPLO patients, shifted dates, new UIDs, no institution or private
  tags) and are redone at every version by the `tools/guia/capturas.py` script, which opens the program without a
  window and photographs each screen. The guide generator accepts `![caption](file.png)`.

## 0.99.86 — faster opening (JPEG-LS) and the opening stopwatch in the log
- JPEG-LS images (Ipê's lossless compression; all stored mammography) are now decoded by pyjpegls (CharLS)
  instead of gdcm: on a 2850×2394 mammogram from your database, 122 ms instead of 280 ms, and viewports decode
  in parallel.
- The decoders and modules the first exam used to load on the spot are loaded a few seconds after the program
  opens.
- Each opening writes to the log the time to the first image, per step (database, toolbar, strip, protocol,
  window, state, image), and when the AI overlays finish loading.
- Release: only `-installer.exe` is published (the transitional `-instalador.exe` copy is gone).

## 0.99.85 — central server client opens the exam while downloading; Linux install
- In client mode, an exam not yet on the computer only opened after all images were downloaded. Now one image of
  each series comes first (the exam opens with the full strip and the hanging protocol builds the viewports) and
  the rest of each series arrives in the background, in batches; the viewports grow by themselves. The status bar
  shows "N of M images", and the log records the exam and the total to download.
- `instalar.sh`: stops with a clear message on old Linux (glibc < 2.34), picks a system Python 3.10+ instead of
  Anaconda's (and rebuilds an old `.venv`) and installs the missing window libraries (`libxcb-cursor0`…).

## 0.99.84 — faster opening of exams with AI SEGs
- The TotalSegmentator organ SEG (thousands of frames) was read on the main screen at every opening and froze the
  exam for seconds. Now the frames come straight from the file bytes (2–5× faster), large SEGs are read in the
  background (the image shows first) and what was already read stays in memory: reopening the exam is instant.
- Drawing only goes through the masks near the current slice, instead of all of them on every paint.
- Measured on a 300-slice exam with a 60-structure SEG: opening from 6.2 s to 1.4 s; reopening from 2.2 s to 0.2 s.

## 0.99.83 — MedSAM2, autoPET and BraTS (extra models)
- **Segment from a box (MedSAM2)**: left-button tool; a box on one slice becomes a 3D mask, propagated up and down,
  and opens in the 3D Segmentation window (volume, axes, SUV, lesion, SEG).
- **autoPET**: FDG-PET lesions by the autoPET II nnU-Net, with the PET/CT's CT resampled onto the PET; MTV, TLG,
  SUVmax and each lesion as a finding.
- **BraTS**: glioma on MRI (post-contrast T1, T1, T2, FLAIR registered and skull-stripped), MONAI SegResNet;
  volumes of enhancing part, necrosis and edema.
- **Settings ▸ CAD/AI ▸ Install the extra models…**: installs the three into the segmentation environment and shows
  what is ready.

## 0.99.82 — structures in 3D and liver lesions by segment
- **3D ▸ Structures**: the exam's segmentations (AI organs, lesions, nodules, SEG/RTSTRUCT) show as colored
  surfaces, together with VR bone or over the MIP, following rotation, cuts and sculpting.
- **Liver lesions** (CT and MRI): open TotalSegmentator tasks `liver_lesions` and `liver_segments`; volume, largest
  axial diameter and segment of each lesion, and tumor burden (% of the liver) overall and per Couinaud segment.
  Each lesion is a reviewable finding.

## 0.99.81 — package names in English
- Release files are now named `Ipe-<version>-installer.exe`, `-windows-portable.zip` and `-linux-portable.tar.gz`.
  The GitHub update finds both the new and the old names.
- Transition: the release also carries `Ipe-<version>-instalador.exe` (the same installer), so versions 0.99.70 to
  0.99.80 can update with one click.
- This release also brings 0.99.79 (a single Ipê per user: clicking the shortcut again brings the open one to the
  front, also from the tray) and 0.99.80 (height and weight for body composition, BMI and Martin 2013 references,
  and a text result for liver steatosis on CT).

## 0.99.80 — weight and height in body composition, and a steatosis result
- Clicking to calculate body composition opens a window with height, weight and sex from the file to check or
  enter (applies to the exam; the file is not changed). In AI findings, **Height and weight…** changes them later
  and recomputes the muscle index, BMI and references without running the AI.
- With weight: BMI and the Martin et al. (J Clin Oncol 2013) references for sarcopenia and myosteatosis.
- Liver attenuation now has a text **result** (Park 2006, Pickhardt 2012): consistent with moderate to severe
  steatosis, possible mild steatosis (liver/spleen < 1.0), no signs, or not classified with contrast. It goes to the
  report and follows corrected numbers.

## 0.99.79 — a single Ipê
- Clicking the shortcut again (or an ipe:// link) no longer opens another copy: the one already open comes to the
  front, also from the tray or the login. The lock is per user and is released by itself if the program crashes.

## 0.99.78 — cleaner right-click menus and AI app icons
- **Viewport**: on top, only what depends on where you clicked (measurement, nodule, BI-RADS finding, symmetry
  axis, DSA); then key image and copy; **Image ▸** (window, color, invert, filter, rotate, mosaic, histogram),
  **Frame ▸** (fuse, reference lines, sync, cine), **Annotations ▸**, **Left button tool ▸** (Navigate, Measure,
  Draw) and the tags; destructive items at the end. Color shows the modality's most used maps plus
  *More colors ▸*. Segmentation left the right-click menu (it stays on the buttons; *Identify vertebrae and discs*
  moved to the Genant button's arrow). DSA only in angiography; symmetry axis on breast MR or with a ROI on the slice.
- **Database**: Open and Report on top; **Organize ▸** (lists, priority, subspecialty, status, comment, database),
  **Documents ▸**, Send/Export, **Tools ▸** (anonymize, fix tags, remove implant only for mammography); Protect
  and Remove protection became a single item.
- **Icons**: each toolbar app has its own drawing (nodules, emphysema, composition, liver, organs, Genant,
  lymph nodes, cephalometry, indices, diffusion), with a gold ✦ on the AI ones.

## 0.99.77 — emphysema per lobe and vertebral fracture (Genant)
- **Emphysema** (chest CT): %LAA−950, Perc15 and volume per lobe, per lung and in total, with the distribution
  (upper, lower or even); warnings for thick slices, sharp kernel, contrast and air calibration (trachea). The
  areas below −950 HU in a SEG shown only on the computed series.
- **Genant** (spine CT or MR): anterior, middle and posterior height of each vertebral body and the height loss
  (wedge, biconcave, crush), with the Genant grade from T4 to L5.
- Both results go to AI findings for review; only what is confirmed goes into the report.

## 0.99.76 — mammography: double-click frames correctly
- In the 1×1 view from double-clicking a view, the breast sat too high with part of it hidden: the zoom and the
  nipple alignment came from the hidden frames. Now the enlarged frame is framed on its own, for its size.

## 0.99.75 — changing the database folder without "WinError 32"
- **Move the files** (Settings ▸ Database ▸ Change the database folder) failed on Windows with *WinError 32* (the
  database held open by background services) and left the program in the new folder with only part of the
  database. Now the move happens at the next start, before the database opens; if something fails, what had
  moved goes back and the program stays in the previous folder.

## 0.99.74 — HTTPS on the internal network, with Ipê's own certificate
- **Central server ▸ Generate a certificate for the internal network…**: Ipê creates an internal CA for the
  service and the server certificate (computer name and IPs), and the server switches to HTTPS.
- **Client ▸ Trust this server's certificate…**: downloads the server's CA, shows the fingerprint to check and then
  requires HTTPS verified with it. **Save the CA (.crt)** to install on Windows (browser and other DICOMweb viewers).
- New dependency: cryptography.

## 0.99.73 — Settings: the group window
- Clicking a group name in the Settings menu (Viewer, Exam protocols, CAD/AI, Reports…) opens a window with all
  the steps of that group in a list on the left. A submenu item still opens only itself, and *All preferences*
  still opens everything.

## 0.99.72 — the installer warns about Visual C++
- Ipê's installer checks for the Microsoft Visual C++ Redistributable (x64) and, if missing, offers to open the
  Microsoft download. Only the segmentation (PyTorch) needs it; Ipê and Python do not. *Install the segmentation*
  gives the same warning before opening.

## 0.99.71 — segmentation installer: PyTorch's Visual C++
- `instalar_segmentacao.bat` checks that PyTorch starts. If it does not (*WinError 126 … shm.dll*, common on
  Windows Server and freshly installed Windows), it downloads and installs the Microsoft Visual C++
  Redistributable and checks again, with a clear message if a restart is still needed.

## 0.99.70 — new version from GitHub, in one click
- On opening (once a day) and under **Help ▸ Check for a new version (GitHub)…**, Ipê looks for the latest
  release. On installed Windows, **Download and install** downloads the installer, checks the SHA-256, closes,
  installs silently and opens the new version. On the portable version and on Linux, it downloads the package and
  opens the folder. *Skip this version*, and **Help ▸ Notify me of new versions** to turn it off.
- A silent update (from GitHub or from the central server) no longer resets the usage mode to "only me" or the
  language to English, and the installer opens the program at the end.

## 0.99.69 — segmentation installer: finds the right Python
- `instalar_segmentacao.bat` checks that each Python **really starts** and answers (before, a broken Python or a
  missing command could pass), lists the computer's Pythons and ignores Windows PYTHONHOME and PYTHONPATH, which
  broke every Python with *No module named 'encodings'*.
- An old environment that does not start is deleted and rebuilt (or renamed, if the folder is locked). If the
  computer's Python does not work, a 3.12 is downloaded just for the segmentation. Clearer network message.

## 0.99.68 — export and import settings
- **Settings ▸ System ▸ Export settings…** and **Import settings…**: one `.ipeconfig` file that goes from Windows
  to Linux and back. It carries the computer and personal settings, protocols, report and sheet templates,
  profiles, SLA, active follow-up, DICOM nodes, AE identities, automation and translations.
- It leaves out what belongs to each computer (database, monitors, login, AE title, token, server/client,
  windows) and folders of the other system. Passwords only if ticked. The same name is updated, not duplicated;
  a copy of the current settings is kept before importing.

## 0.99.67 — the installer asks for the program folder and the database folder
- The Windows installer always asks for the **program folder** and the **database folder** (on an update, already
  filled in with the previous ones). It refuses Program Files (it installs without administrator rights) and a
  database inside the program folder. A database with studies is not swapped for an empty folder: the installer
  warns, and the program moves it, under Settings ▸ Database.
- Command line: `ipe-cli set-data-dir FOLDER`.
- The guide explains how to uninstall (Windows Installed apps) and what stays on the computer.

## 0.99.66 — import RAR, 7z and other archives
- **File ▸ Import archive (ZIP, RAR, 7z)…** and drag-and-drop now also open RAR, 7z, TAR (gz/bz2/xz), ISO and CAB.
  RAR, 7z and ISO use 7-Zip, if installed, or the tar that ships with Windows 10/11; WinRAR also works for RAR.
- Deflate64 ZIPs (what Windows makes for large files) now open through 7-Zip or the Windows tar.
- Split archives (.part1.rar, .7z.001): send all the parts, or just the first. An archive inside an archive also
  opens. Password-protected archives give a message instead of hanging.

## 0.99.65 — abdominal organs and lymph node levels only on the computed series
- The abdominal organ segmentation and the lymph node level map appear only on the series they were computed on
  (and its reconstructions), no longer on every series of the study, where they fell out of place.

## 0.99.64 — breast: fuse by dragging, colour maps, findings by markers
- **Fuse by dragging**: drop the series on the viewport's "Fuse on top" corner; and right-click ▸ Fuse this
  viewport over… for any dynamic map, phase or ADC over another viewport.
- **Colour maps** in the dynamic study: *Time in colour* (colour = time to peak, brightness = enhancement) and
  *Phases in colour* (RGB = early, intermediate, late).
- **BI-RADS findings by markers** in mammography: mark on CC and MLO, table with distance from the nipple,
  quadrant, clock position and third, and send to the BI-RADS report.

## 0.99.63 — study status
- **Status** column in the database: unread, being read, urgent, reviewed — automatic, from access, report and
  priority; change it by hand with a right-click (✎), filters in **Work ▾** and the "mark as reviewed" action in
  the viewer.

## 0.99.62 — complete lung nodule
- **Click nodule** on CT (right-click ▸ Lung nodule here): threshold segmentation, separated from vessels and
  pleura, optional ground glass; the same numbers as the AI; save as a confirmed finding or follow it as a lesion
  right away.
- **The same nodule in the prior study** (by the registration, or probable by lobe and distance): growth of the
  mean diameter and volume and doubling time, in the dialog, the Findings list and the report. The new
  measurement joins the lesion already being followed.

## 0.99.61 — breast round P2
- **Nipple alignment** in mammography: in the same screen row, both breasts with the nipple at the same height
  (protocol option; "by the middle of the breast" as before). Mirrored **zoom and pan** now also on the bar.
- **Invert only the breast**: tissue inverted, background black, in all viewports.
- **★ Slice**: the tomosynthesis slice as a key image, with the slice number; shortcuts to jump to the next
  and previous marked slices.
- **US** and **RM** cells in the mammography protocol: the patient's latest ultrasound and latest MRI
  (`RM:T2` picks the series).
- **Hand-set symmetry axis** for the mirrored ROI (right-click ▸ Symmetry axis).

## 0.99.60 — PET in follow-up (item 7, part 2)
- **SUL** (Janmahasatian lean body mass) stored with every PET measurement; PERCIST uses SULpeak.
- **PET…** button in the lesion panel: **liver** reference (3 cm sphere, by click or automatic from the liver
  segmentation) and **mediastinum**, **PERCIST threshold** (1.5 × liver + 2 SD), warning when the liver is
  not comparable between studies.
- **Deauville / Lugano** criterion: proposed score per lesion and per study (change it with a right-click)
  and the metabolic response.
- **Q.Check** of the PET header, for the study and against the baseline (uptake, weight, dose, unit,
  corrections, reconstruction, scanner).

## 0.99.59 — follow-up across dates (item 7, part 1)
- **Linking by position**: a measurement made in the follow-up study at a lesion's location (within 10 mm,
  carried to the prior by the registration) links to it automatically. Without a registration, or with two
  lesions nearby, it does not link.
- **Follow-up…** in the lesion panel: lesions not yet measured in this study, one by one — **repeat** the
  measurement at the estimated location (prior outline as a shadow), **too small** (5 mm), **absent**, stable
  or progression.
- **Nadir** in the panel (row and ▼ mark) and the four dates (baseline, nadir, prior, current) in the summary.

## 0.99.58 — saved analysis state
- The study **reopens as you left it**: layout, series, slice, window, zoom, pan, rotation, colors, active
  viewport, priors (linked again), panels and the dynamic parameters (back on with one click). Per user, only in
  Ipê (on the central server for all workstations).
- **View ▸ Analysis state**: reopen, back to factory, use the prior study's arrangement or open it alongside as
  it was. Settings ▸ Viewer ▸ Analysis state on opening.

## 0.99.57 — PDFs and images attached to the study
- Drag a **PDF** or an **image** onto the open study, or in the database with a study selected (with
  confirmation), or right-click ▸ **Attach a document…**: it becomes DICOM inside the study (encapsulated PDF
  or secondary capture image) and follows the study's routing rules. Other formats: save as PDF.
- **Study documents…**: the study's PDFs open inside the program.

## 0.99.56 — profiles by group and computer and updates through the server (wave B2 and B1)
- **Profiles by group and computer** (Settings ▸ Users): preferences sent by the server per computer (with
  wildcards), user or access profile; capture from a set-up computer; enforced keys.
- **Updates through the central server** (Settings ▸ Network): publish the installer to the test and stable
  channels, promote and remove; the client warns at sign-in, downloads, checks the SHA-256 and installs in one
  click.

## 0.99.55 — OAuth2/OIDC on DICOMweb nodes and encrypted passwords (wave B3)
- DICOMweb node with **OAuth2**: client credentials, username and password (Keycloak) or a fixed token; the
  token address can be the OIDC issuer (automatic discovery); token renewed on its own and one retry on 401.
- **Encrypted passwords**: the password, token and client secret are stored encrypted in the database (DPAPI
  on Windows; a local key elsewhere); old plain-text ones are encrypted the first time they are read.

## 0.99.54 — AI in the report text (wave B5)
- **AI ▾** button in the report: **local check** (offline; empty field, measurement without a unit,
  laterality, sex × organ, BI-RADS in the text × form, recommendation × category, empty impression), also
  **before signing**; and, with a configured model (Ollama, OpenAI-compatible server or the Anthropic API),
  **refine the text**, **generate the impression** and **point out errors** — always as a suggestion to accept.
- The text goes without the patient's name, ID, accession and birth date; the API key is stored encrypted.

## 0.99.53 — productivity panel (wave B6)
- **Reports ▸ Productivity…**: signed reports by radiologist, modality, subspecialty, priority or day, with
  amendments, median and p90 from arrival to signature and the share on time; pending now; CSV. Users who do
  not manage users see only their own reports.

## 0.99.52 — worklist with priority, subspecialty and deadline (wave B4)
- **Priority**, **Subspecialty**, **Report deadline** and **SLA** columns (left / due in / overdue; on time or
  late once signed), from service rules and changeable by right-click.
- **Work ▾**: unreported by deadline, overdue, due within 2 h, urgent studies and my subspecialties.
- Rules in **Settings ▸ Reports ▸ Priority, subspecialty and deadlines (SLA)…**.

## 0.99.51 — patient recall and mammography filters (wave B8 and B7)
- **Patient recall**: a signed BI-RADS 0 or 3 report creates the request to call the patient back (30 and
  180 days, configurable; 4 and 5 optional). **Reports ▸ Patient recall…**: deadlines, overdue items,
  contacted / scheduled / closed with history, CSV export; the patient leaves the list on her own when a new
  breast study of hers arrives.
- **Breast ▾** in the database: ready-made filters by BI-RADS, density, unreported, screening or diagnostic
  and patient recall; new **BI-RADS**, **Density** and **Patient recall** columns.

## 0.99.50 — liver iron at 3 T and LIC range
- **Liver MRI**: at 3 T, liver R2* is divided by 2.05 for the 1.5 T equivalent (Alam et al., JCMR 2016)
  and then goes into the Wood calibration — the finding shows the equivalent R2* and the LIC. Before, 3 T
  gave no estimate.
- **LIC range** next to the number: 3.2–7 mild, 7–15 moderate, > 15 mg Fe/g severe (reference text).

## 0.99.49 — liver fat and iron on MRI
- **Liver** (abdominal MRI): the liver, spleen and segments come from TotalSegmentator and the measurements
  from the scanner maps — **PDFF** (median, p25–p75 and by segment) and **R2\*** (with T2\*, the spleen and,
  at 1.5 T, the iron estimated by the Wood 2005 calibration); with the in/opposed-phase dual echo, the fat
  signal fraction. Tang 2015 PDFF reference as text.
- The numbers are reviewable findings (Applications ▸ AI findings); automatic in Settings ▸ CAD/AI.

## 0.99.48 — phases left out, curve descriptors, mirrored ROI
- **Dynamic ▸ Parameters**: **phases left out** (the one that moved leaves the maps and curves; not the
  initial, the late, nor two in a row) and **baseline from the mean of the pre phases**; a warning with a
  single pre phase.
- **New maps and columns**: contrast arrival (BAT), washout (steepest descent after the peak), iAUC90 and
  mean enhancement time (MRT).
- **Mirrored ROI** (right click on the ROI): the ROI on the other side, mirrored about the midline plane — on
  the same slice (axial/coronal) or on the other side's slice (sagittal) —, with the lesion / contralateral
  ratio.

## 0.99.47 — body composition at L3 and liver attenuation
- **Composition** (abdominal CT): on the axial slice through the middle of L3, muscle area, muscle density,
  visceral, subcutaneous and intermuscular fat; with the height in the file, the muscle index (Prado 2008
  reference as text). Liver and spleen: mean HU, liver − spleen and liver / spleen, with a warning when
  contrast was given.
- The numbers are reviewable findings (Applications ▸ AI findings); automatic in Settings ▸ CAD/AI.
- The segmentation installer now downloads *trunk_cavities*.

## 0.99.46 — reviewable AI findings; lung nodules
- **AI findings** (Applications ▸ AI findings): each candidate an AI points out is *suggested*, with position,
  numbers, model, series and warnings; you **confirm, correct or dismiss** them one by one, with who and when.
  Only what is confirmed or corrected goes to the report; a confirmed one can become a **tracked lesion**.
  Running again does not redo what was already reviewed.
- **Lung nodules** on CT (Nodules button, or automatic in Settings ▸ CAD/AI): TotalSegmentator
  *lung_nodules* — lobe, longest and mean diameter, volume, mean HU, solid part and proposed consistency.
- The segmentation installer now downloads *lung_nodules* and *total*.

## 0.99.45 — typed zoom, cloned ROI, doubling time, derived series that say where they came from
- **Typed zoom**: double click the "Zoom N%" in the corner ▸ fit, 1:1, 50 to 400% or *Type the zoom…*
  (`150`, `2x`, `1:1`).
- **Clone the ROI** (right click on the ROI): the other viewports receive the ROI at the same position in the
  patient, with the statistics of their image; between different studies, only with the viewports linked or
  registered.
- **Doubling time** in lesion tracking, by volume or by diameter (assuming a sphere); without growth, "not
  applicable".
- **Amber badge** when the viewport is linked in sync to viewports of another Frame of Reference.
- **Slices not shown**: when scrolling fast, how many slices never reached the screen appears for a moment.
- **Exporting different patients in a single package** (CD with viewer or .zip, identified) asks first.
- **Derived series** (reconstructions, maps, captures) write the parameters in *Derivation Description* and
  the source images in *Source Image Sequence*.

## 0.99.44 — editing limits, extended statistics, registration check
- **Structures ▸ Editing limits**: area (everywhere, only inside a structure, only outside the others), an
  intensity range valid for every tool, and **overwrite** (what one gains leaves the others).
- **Extended statistics** of the structure: median, 10th/90th percentiles, skewness, kurtosis, entropy,
  uniformity, largest diameter (Feret), sphericity, elongation and flatness; **Copy the numbers** (one line
  per structure, for the spreadsheet).
- **Check the registration** with the other study: checkerboard, curtain that follows the mouse, difference
  and blend, using the rigid-registration matrix.

## 0.99.43 — mosaic in the viewport; CAD hidden until revealed
- **Slice mosaic** (right-click ▸ Mosaic, or shortcut): 2 × 2, 3 × 3 or 4 × 4 consecutive slices of the same
  series inside one viewport; the wheel turns the page; double-click returns to the normal viewport on that
  image.
- **Read first, see the CAD after** (Settings ▸ CAD/AI): CAD marks start hidden in each study; **CAD/AI ▸
  Reveal the CAD** (or the shortcut) shows them and says how long you read before.

## 0.99.42 — identity masking profiles
- **Hide patient data** gets profiles (button arrow): **Hide everything** (as before), **Screen**
  (pseudonym, real dates), **Teaching** (pseudonym, dates shifted by the same number of days for the whole
  patient — the interval between studies stays) and **Publication** (no dates or device). They apply to the
  viewport, the tab title and the database list; the viewport corner shows the profile in use.
- Anonymized export gets **Shift the dates**, checked automatically in the Teaching profile.

## 0.99.41 — key images and annotations in DICOM; draft measurements
- **Save key images and annotations in the study** (Key button): key images are written as a **KO** and
  measurements, arrows and texts as a **GSPS**, with each measurement's value beside it; they go to the
  PACS with the study and open in other viewers.
- An incoming **KO** marks the key images here; with several **GSPS from other systems**, only the most
  recent is shown; **Bring the measurements in for editing** (CAD/AI button) turns the measurements of an
  outside SR or GSPS into Ipê measurements.
- **Draft measurement** (right-click ▸ Draft, or a preference for every new measurement): dashed, it does
  not go to the SR, the GSPS, the report, the spreadsheet or lesion tracking.
- Fixed: the measurements **SR** used only the tag's pixel size — a measurement calibrated by hand or on
  ultrasound came out in pixels. It now uses the same scale as the screen (checked on the archive: 10, 20
  and 50 mm).

## 0.99.40 — structures: edit masks and save SEG / RTSTRUCT
- New **Structures** window (3D button, or CAD/AI): list of the study's masks with name, color, type
  (lesion, organ, other), volume, *locked* and source; imports saved lesions, SEG segments (including the
  AI ones) and RTSTRUCT contours.
- **Brush and eraser** on any viewport and plane of the study (disc in the plane or 3D sphere, radius in
  mm, option to paint only within the clicked intensity range, never over locked structures).
- **Grow / shrink** in mm, **largest island only**, **remove small islands**, **fill holes**,
  **interpolate the slices** between two drawn ones, **trim by range**, **merge / subtract / intersect**;
  undo and redo.
- **Save SEG** (with each segment's type) and **save RTSTRUCT** (contours along the pixel edges, holes as
  inner contours); **update the saved lesion** with the corrected mask and volume; send the volumes to
  the report.
- Measured on the archive: the AI SEGs (abdominal organs, cephalometry, implant) are imported, corrected
  and written as RTSTRUCT in under 1 s per structure.

## 0.99.39 — rigid motion correction in the dynamic study
- In the **Dynamic** window (and in the dynamic editor under Settings), **Include rotation**: besides
  translation, rigid registration of each phase onto the pre-contrast; a phase rotated 0.75° or more is
  resampled in 3D before the maps, the curves and the lesion capture. The panel title shows the largest
  displacement and rotation corrected.
- Measured first on the archive: in 6 breast MRIs (11 phases) the rotation between phases was 0–0.5° and
  the translation under 1.3 mm — so the option is off by default and, below the threshold, the phase keeps
  the translation only (no resampling blur).

## 0.99.38 — rigid registration between studies
- **Align automatically with the other study** now performs **rigid** registration (3D rotation and
  translation), with correlation (same sequence) or mutual information (other modality or sequence),
  over several resolutions; the quality is shown in the status bar.
- When the other study is rotated 1° or more, the program offers to **save it in this study's plane**
  (new series with this study's geometry and Frame of Reference): both then move together slice by slice.
- The registration matrix is stored; validation by point pairs (mean and maximum error in mm).
- Checked on the archive: real 3D brain MR with a known transform, mean error 0.4 mm in 6 s.

## 0.99.37 — diffusion on any MR
- **Diffusion** button (also under Applications): **ADC map** from the series' b-values (regression over
  all checked b), saved as an MR series of the study in ×10⁻⁶ mm²/s, with a noise threshold and minimum
  R²; **synthetic DWI** at a chosen b, labelled as synthetic; **ADC in an ROI**, with the scanner's ADC
  and the signal at each b side by side, and the sentence for the report.
- The b-value comes from the file (standard, GE, Siemens, Philips); on anonymized GE series the b0 is
  inferred; with no b in the file, it can be typed. Warnings before computing: single b, no b0, low b,
  incomplete slices, different TE.
- Checked on the archive: on the brain the ADC matches the scanner's (ratio 1.0002).

## 0.99.36 — usage-mode plan completed
- **Automation rules with an owner**: scheduled queries, priors, routing, dynamic preparation and
  automatic management get *Visible to* (Everyone / Only me / chosen users) and a column in the list;
  their own tab in personal and shared settings, with *Copy for me*. All of them still run.
- **Where automation downloads go**: to the shared database (they used to go to the bank of whoever was
  logged in); a personal query can send them to its owner's bank. A **prior** goes to the same bank as
  the current study.
- **References** for cephalometry and skull indices: mine only, or for everyone on this computer.
- **External calls** (RIS, link, API) no longer open another user's personal studies (the administrator
  can, and it is logged).
- **Case lists travel** with studies between this computer and the central server (folder, list,
  friendly name, history, answer and notes, without duplicates).
- **Client mode**: a new study downloaded from the PACS follows "my bank on this computer".
- Fix: saving a rule's configuration without the owner no longer erases the owner.

## 0.99.35 — translation review
- **Texts that stayed in Portuguese** in the English or Spanish program: about 650 new texts translated,
  including the AI screens and messages (CAD/AI, segmentation, spine, cephalometry, lymph nodes, skull
  indices, implant, AI tasks), automatic management and the program's closing message.
- The status bar, tray notices and hand-drawn tooltips are now translated.
- Sentences assembled at run time (with numbers, names and steps inside) and multi-line texts are
  translated piece by piece; names such as "Abdominal segmentation" used to come out half translated.
- Checked by opening the program in English and Spanish and going through menus, buttons, Settings
  windows and the AIs.

## 0.99.34 — fixes: database in English and cancelling AIs
- **Empty database in English**: the "All" modality filter was searching for a modality called "All".
  Fixed for every drop-down list: the screen shows the translation and the program reads the original.
  Menu permissions (import, export, configure) and opening the right Settings page also only worked in
  Portuguese; fixed.
- **AI tasks that would not cancel**: a segmentation started in the viewer was destroyed when the study
  was closed, but the task stayed "running" forever, the study stayed "busy" (no other AI could run)
  and Cancel did nothing. It now keeps running with the study closed and saves its result; Cancel always
  closes the task (forcibly, if the job does not stop within 15 s) and releases the study.

## 0.99.33 — English by default
- The program and the README now default to **English**; Portuguese and Spanish are still available.
- The Windows **installer** asks for the language on its first screen (English selected) and saves it
  for the program; `instalar.bat` and `instalar.sh` ask too. The portable package asks on first launch,
  with English selected. Existing users keep the language they chose.
- New command `ipe set-language en|pt-BR|es`.
- README: `README.md` in English (now complete), `README.pt-BR.md` in Portuguese, `README.es.md`.
- GitHub release notes are now in English.

## 0.99.32 — following the AIs
- **AI tasks**: progress (queued, building, running, saving, done, error) and **cancel**, also for the ones
  that run by themselves when an exam arrives. From the Applications button, the View menu and the
  "⚙ AI: …" notice on the status bar. Cancelling saves nothing to the exam.
- **Database**: ✦ on exams with AI results (the tooltip says which) and ⚙ while an AI is queued or running;
  **AI** column.
- **Abdominal organs** in the viewer (own button on abdomen CT/MR and in the Applications button).
- **Settings windows** shrink and maximize (the minimum used to be almost the screen size).

## 0.99.31 — wave A (ideas from Weasis ViewerHub and Eden)
- **Report in progress** on the central server: whoever opens the report holds it; the next one chooses
  read-only or take over (logged), and the server refuses saving a report you do not hold.
- **IHE IID opening** (`/IHEInvokeImageDisplay`, `requestType`) and filters in the link and the API:
  most recent exams, modalities, period, description; several IDs and UIDs.
- **Encrypted ipe:// link** (`c=`): no patient data in sight, built with the token, valid for 24 h.
- **Intensity profile** along a ruler or polyline, with a chart.
- **Remove the CT table** in MPR and 3D.
- **Exam history** on right click; **delete a single image**, logged.
- **Close the exam automatically** when the report is signed or after idle time.
- **ILO report template** (pneumoconiosis).

## 0.99.30 — three-level settings
- **Display and mammography protocols, breast dynamics layouts, sheet templates, report templates and
  case lists** can now be service-wide, shared with chosen users, or personal.
- Changing a service item without the configure permission creates a personal copy that only you see.
- **Settings ▸ Users ▸ Personal and shared settings…** shows and changes who sees each item; case lists
  have **Visible to** on right click.
- Shortcuts, mouse and presets: go back to the computer default or make yours the default.
- In client mode the server stores and enforces everything (another user's personal lists are not served).

## 0.99.29 — collapse the database panels (Weasis-style)
- **Locations and lists** (left) and **Series and comments** (right) collapse to a strip on the edge
  with the ◂/▸ button in their title; one click on the strip brings them back at their previous size.
  The exam list gets the full width.
- The **Lists** button and the **View** menu open and collapse the panels; the state is remembered.

## 0.99.28 — personal bank on the server or on this computer
- **Client mode**: the Locations panel shows the **Central server** and **This computer's database**; the
  local one opens without a network and works as a case bank.
- **Right click ▸ Bank**: copy or move from the server to this computer, and send from here to the server
  (to my bank or to the shared one). Reports, measurements, annotations and key images go along.
- **Exams I import go to "my bank on this computer"** (not uploaded) or to my bank on the server
  (uploaded already marked).
- **Send a whole database to the server** (migrating a computer that became a client); the administrator
  sends each exam to its owner's bank.
- **The server enforces the bank**: another user's personal exam does not show up in searches, DICOMweb or requests.
- Changing the usage mode warns what happens to the exams.

## 0.99.27 — personal and shared database
- Locations ▸ Database: everything I see, my database, shared, shared with me; the administrator also sees
  each user's database. "Database" column in the list.
- Right click on an exam ▸ Database: move to my database, to shared, share with…, and (administrator) hand
  to another user. The exam stays a single copy: only the mark changes.
- An exam arriving at a personal identity's AE goes to its owner's database; what you import or download
  follows your choice.
- Access log entries when the administrator opens someone's personal database or exam; hand over the
  whole database of someone who left.

## 0.99.26 — "Visible to" in settings
- DICOM nodes, identities, print servers, print rules and auto-film rules get a "Visible to" field: everyone
  (service), only me, or me and chosen users.
- Day-to-day choices show the service's, your own and what was shared with you; the administrator sees and
  edits everyone's in the settings screen.
- Users without the configure permission open "My DICOM nodes".

## 0.99.25 — usage mode on first use
- On first launch the program asks how it will be used: just me (opens without login), several people on
  this computer (creates the administrator there), this computer is the group server, or connect to a
  server. Works for the installer, the portable package, `executar.bat` and Linux.
- Settings ▸ Users ▸ Usage mode changes it later.
- Sign in with the Windows/Linux account, without a password, for users linked to that account.

## 0.99.24 — security review
- `ipe://` links without the token no longer open on their own: the program asks first (or accepts /
  refuses, in Network ▸ External call). With `&token=` in the link it opens directly. Constant-time token
  comparison.
- DICOM node: new "Registered nodes only, checking the node's IP" option.
- DICOM printer: new printers accept only the local network (existing ones unchanged).
- Central server: 5 wrong passwords in 10 min block the address for 10 min; warning when running without
  a certificate (HTTP).

## 0.99.23.1
- Fix: adjusting the spine numbering (e.g. sacralized L5) changed only the clicked tab; the other screens of the exam and a duplicate copy of the same SEG kept the old name. Now all are refreshed.

## 0.99.23 — transitional vertebra and spine numbering
- Fix: moving one level up in the lumbar spine produced two S1s; now the last free vertebra becomes S1,
  the sacrum S2 and the disc S1-S2; renumbering out of the spine is refused with a warning.
- Numbering by the physical sequence, counted from C2 (in the series or another series of the exam) or
  from the last rib (T12, CT); AI names only without an anchor.
- Transitional vertebra named lumbarized / sacralized (S1 lumbarized, L5 sacralized, L5 fused to the
  sacrum), thoracolumbar transition, rib pair count, rudimentary disc and suggested Castellvi.
- Right click ▸ Spine numbering ▸ Adjust…: "this vertebra is…", transition, Castellvi and the report
  sentence; saved with the exam, with a warning on the patient's next exam if the numbering differs.

## 0.99.22 — cheap round of the AW plan: seals, patient mix, windows, measurements and output
- Integrity seals at the top of the viewport: lossy-compressed mammography in red ("not suitable for
  reporting"), lossy compression elsewhere, Modality LUT table, non-square pixel, derived image.
- Patient mix: red seal when viewports show different patients; an external call bringing another
  patient asks (close the previous on all monitors / keep both / don't open) or follows the setting;
  the film asks before mixing patients.
- Switch WL through the windows stored in the file; typed window; "save current window as preset"
  with per-modality preset lists.
- Landmark blend in dynamic and DSA subtraction; temporal MIP and temporal mean maps.
- Reference ROI (others show % of it); 3D ruler; thick-slice warnings and optional ± uncertainty.
- AI result status (automatic / edited * / accepted by whom and when), stored with the exam.
- Copy (Ctrl+C) with its own annotation level and a minimum stamp (series, window, scale, processing).
- Fix: a PACS reply (priors, save without implant) arriving after the tab closed raised an error; now discarded.

## 0.99.21 — lymph node levels: skull base from the jugular veins
- The skull base (top of levels II and V) now comes from the top of the internal jugular veins or
  internal carotids; TotalSegmentator's skull includes the mandible.

## 0.99.20 — cervical lymph node levels
- Lymph node level map (I–VII, right/left) on neck CT from TotalSegmentator landmarks and the imaging
  rules of staging, labeled in any plane; a lesion segmented with the Segment tool gets its level.

## 0.99.19 — olfactory bulbs
- New guided measurement: olfactory bulb volume by planimetry (Cavalieri) on coronal T2, and
  olfactory sulcus depth.

## 0.99.18 — head indices measured on SynthSeg's 1 mm grid
- Measurements now use SynthSeg's 1 mm segmentation (thick 2D series gave a one-pixel 3rd ventricle);
  SWAN, phase, angio and perfusion series are no longer picked.

## 0.99.17 — automatic head indices (SynthSeg)
- Evans index, 3rd ventricle width, callosal angle and hippocampal/ventricular volumes from SynthSeg
  (DIPY's PyTorch version) on head MR of any sequence or CT, with the same review window; the MRPI 2.0,
  Evans and callosal angle guided measurements open pre-filled. Re-run instalar_segmentacao once.

## 0.99.16 — automatic cephalometry on arrival
- **Settings ▸ CAD/AI ▸ Nasopharynx cephalometry**: runs automatically when a CT arrives, filtered by
  the study description, with the preferred series, maximum thickness, minimum slices and
  destinations. The numbers are stored in the review image, so the Cephalometry button reopens them
  without running again. The measurement lines show in any plane that contains them
  (reformatted sagittal, axial, oblique); “Show in viewport” jumps to each one.
- Every segmentation and AI overlay (SEG, RTSTRUCT) now also shows in reformatted planes.

## 0.99.15 — automatic nasopharynx cephalometry
- **Cephalometry** button (face, nasopharynx and neck CT): TotalSegmentator (open tasks) finds the
  palate, pharynx, hyoid, mandible, tongue and cervical vertebrae, and Ipê measures the minimal
  airway cross-sectional area perpendicular to the airway axis, soft palate length and thickness,
  posterior airway space, hyoid to mandibular plane, tongue size and the hyoid spine level.
- Review window with the source of each number (automatic or edited), manual measurement, editable
  references and report text; a review image with the lines goes into the study.

## 0.99.11 — DicomViewer becomes Ipê
- New name and icon (the yellow ipê flower); source code published on GitHub under GPL-3.0.
- The data folder, the factory AE title `DICOMVIEWER`, `dicomviewer://` links and
  `python -m dicomviewer` keep working; the new link is `ipe://`.
- Prior studies chosen above the thumbnail strip; clicking an empty viewport lists the series.

## What's new in 0.15.1

The blue line of text on the left of each frame was replaced by a **small mouse icon**. Hover it and a
balloon shows what each button does right now (left, right, middle, wheel, Ctrl+wheel, Shift+wheel); the
icon's left button lights up in amber whenever a tool other than window/level is active, and clicking the
icon opens the left-button tool list. Text painted directly over the image (Im 31/60, Thk 3.0 mm, W/L,
FOV), the film and the charts are now translated too, and the catalog grew to 2708 entries.

## What's new in 0.16 — several study locations

Like the *Sources* panel in OsiriX/Horos, the left column of the Database tab now has **Locations**. One
click switches location and the study list becomes that folder's. Each location carries the whole database
inside its folder (`dicomviewer.sqlite`, `Storage/`, a marker file), so an external drive opens on another
computer with everything: studies, case lists, comments, measurements and reports. Adding a location
**copies nothing** — files already in the folder are only indexed. Right-click a study to *Copy to
location*; the source files are never touched. Offline locations (drive unplugged, network down) are shown
in gray and come back when the drive does. PACS nodes appear in the same panel.

## What's new in 0.26 — comparing the study's images: DMSA, parathyroid, thyroid and transit

Four studies do not fit the curve window, because their arithmetic compares **separate images**:
DMSA (anterior × posterior), parathyroid (early × delayed), thyroid (thyroid × syringe) and
colonic transit (24 h × 48 h × 72 h). There is now a window for that — **NM ▸ Compare the study's
images…**

- **Each image is a row**, with its **role** and the **time read from the header**. Workstation
  screen captures are left out: they are the report sheet, not a measurement image.
- **Regions are drawn on each image** — the kidney does not fall on the same pixel in ANT and
  POST. **Copy** and **Copy mirrored** save the rework; mirrored is the right one for ANT/POST,
  because it keeps both regions the same area.
- **Decay correction between the images**, on by default. It is what makes a syringe measured at
  9:00 comparable with a thyroid measured at 11:00.

**The calculations**: DMSA relative function by the geometric mean √(ANT × POST); parathyroid dual
phase (decay-corrected, otherwise Tc-99m decay alone would look like 50% "retention" in 6 h);
thyroid uptake against the syringe standard; colonic transit geometric centre; and a free mode with
just the counts.

## What's new in 0.25 — one recipe per study: gastric, DISIDA, salivary glands and ratio

The curve window gained an **Exam** box. Picking the exam changes three things at once: the ready
region names, the calculation, and what the window asks for.

- **Renogram** (as in 0.24).
- **Gastric emptying** — % retention at 30 min, 1 h, 2 h and 4 h, plus T½. A time point the curve
  does not reach shows as **—**, never extrapolated.
- **Gallbladder (DISIDA)** — ejection fraction from the maximum before the stimulus and the minimum
  after it. The window asks when sincalide was given and marks it on the chart; without it, the
  program uses the whole curve's peak **and says so**.
- **Salivary glands** — relative uptake per gland (summing 100%) and excretion fraction after the
  stimulus.
- **Lesion / normal side ratio** — per-pixel mean of each region and the ratio between them.
- **Free** — the curve's general numbers only.

**The guideline reference values appear under the table**, as text next to what was measured. The
program does not classify: it never writes "delayed" or "obstructed".

**Condensed image**: each frame becomes a column and time becomes the horizontal axis — how reflux
and transit are read without stepping through the cine.

## What's new in 0.24.1 — freehand, automatic contour and double-click on the views

- **Freehand** is now an option in the "Shape" box: drag over the image and the trace becomes the
  region, closing on itself.
- **Automatic contour**: draw a rough region around the target, select it and click **Automatic
  contour**. The contour follows a threshold as a **% of that region's maximum** (40% by default)
  and takes **only what is connected to the hottest pixel** — two nearby kidneys do not merge into
  one region. It never escapes the box you drew, and changing the threshold recomputes inside the
  same box, so it can grow back.
- **Mirror R/L works with the automatic contour**: the mask is mirrored with the same area, which
  is what relative function requires. To make the other side follow its own kidney instead, select
  the mirrored region and click **Automatic contour** again.
- **Double-clicking a nuclear medicine series** opens **all its views side by side**, whatever they
  are called — ANT/POST, RAO/LPO, laterals, energy windows — with the same window and linked zoom.

## What's new in 0.24 — nuclear medicine phase 2: regions, curves and the renogram

The machinery seven studies share. Renogram, salivary glands, dacryoscintigraphy, radionuclide
cystography, gastro-oesophageal reflux, gastric emptying and the three-phase bone scan are all the
same thing: count a region's pixels in each frame, subtract background, put them on the right time
axis and apply a formula. Only the formula changes.

- **Its own analysis window** (**NM ▸ Time-activity curves by region…**): image with the regions on
  the left, chart and table on the right. It opens with **all frames added** — a single 2 s frame is
  too noisy to draw a kidney on — and the slider steps through frames when you want.
- **Mirror R/L**: draw one kidney and the other appears mirrored about the vertical axis, with the
  same background method — which is how both regions end up the same size, as relative function
  requires.
- **Three ways to subtract background**: a background ROI of its own, a **ring around the region**
  (with one pixel of clearance, so it does not measure the region's own spill) or a fixed fraction.
  The chosen method is recorded next to the result.
- **Counts per second**, on by default. With a 2 s flow phase and a 30 s dynamic phase, not dividing
  by duration produces a 15× step that does not exist in the patient.
- **Each point sits at the middle of its frame**, not at the start — enough to ruin a T½ otherwise.
- **Full renogram**: relative function by the integral method (1 to 2.5 min), time to peak, T½ after
  the peak and the 20 min/peak ratio. **A T½ that was not reached reads "not reached"**, never a
  large number.
- **Optional decay correction**; with no half-life in the file the program says so instead of
  correcting wrongly.
- **Export CSV** and **Send to the report** — numbers only, no interpretation, and nothing leaves on
  its own.

The program carries **no reference values** and never writes "obstructed": it returns the numbers
and what happened to the curve.

**Also in this version:** the workstation's report sheet (the screen capture handed to the patient
and the referring physician) is marked as a **key image automatically** on import, recognised by
what it is in the standard rather than by its description. **Nuclear medicine studies already in
the database are marked too**, by a background pass when the program starts — nothing needs
re-importing.

## What's new in 0.23.1 — nuclear medicine checked against real studies

Three things the DICOM standard says to record and the cameras do not. Found by opening 146 real
nuclear medicine series, and each one became a change:

- **The view (ANT, POST, LAT) is rarely in the header.** Only whole-body series carry the
  `ViewCodeSequence`; elsewhere the program could only show "Detector 1" and "Detector 2". It now
  reads the abbreviations from the **series description** — "ANT POST PERF", "LD LE PERF" — and
  accepts them only when their number matches the number of detectors. A view obtained that way is
  labelled **"ANT (from the description)"**, in a different color, with a warning in the status
  bar: swapping anterior for posterior flips right and left in the report, so the program never
  hides that it was inferred.
- **One series can mix a two-detector file with a one-detector file**, which used to split it into
  parallel views that did not match. The axes are now decided for the whole series.
- **`SeriesType` comes empty**, so the study type is derived from the vectors themselves, and SPECT
  projections now count as tomography even without a slice axis.

**On SUV in SPECT/CT: not possible, and now confirmed.** None of the 146 series carries the
quantitative scale (`Units` or Real World Value Mapping) — it is all raw counts. In PET, which does
carry `Units = BQML`, SUV keeps working.

## What's new in 0.23 — nuclear medicine: the study stops being a pile of frames

First stage of the nuclear medicine module. An NM file stores several images in a single cube, and what
says what each frame is are the **group 0054 vectors** in DICOM: detector, energy window, phase, slice,
projection, time. Without reading those vectors — which most generic viewers do not — a renogram or an
ANT/POST whole body shows up as a meaningless pile of frames.

- **The series opens as the parts it is made of.** In the left strip, right under the NM series, one
  line per view: `↳ ANT`, `↳ POST`, `↳ Phase 1 · 20 × 2 s`, `↳ ANT · Tc-99m`… Each can be dragged into
  a frame on its own. Works both when the camera writes everything into one file and when it writes one
  file per view.
- **NM button on the toolbar: "Anterior and posterior side by side"**. Opens ANT and POST in two frames
  **with the same window** — computed over both images together, so neither saturates — and with
  **window and zoom linked**. Comparing ANT with POST under different windows is a reading error, so the
  program does not let it happen by accident.
- **Inverted grayscale by default** in nuclear medicine (uptake dark), the convention of the field. It
  can be turned off in the NM button menu.
- **Geometric mean √(ANT × POST)**, computed on the fly, as a third view. The posterior is mirrored
  before combining — without that the arithmetic adds the liver to the spleen.
- **Real timing in dynamic studies**: each frame's duration comes from the phase sequence (0054,0032),
  not from a single value. In a 20 × 2 s + 20 × 30 s study the program knows frame 21 starts at 40 s —
  this is what will support the time-activity curves of the next stage.
- **Decay correction and counts per second**, with the half-life read from the header and, when missing,
  from a table (Tc-99m, I-123, I-131, Ga-67, In-111, Tl-201, Lu-177).
- **Nuclear medicine phantoms** in the sample data: a whole-body bone scan with ANT and POST in one file
  and a renogram with a 2 s flow phase and a 30 s dynamic phase.

Not yet: ROI time-activity curves, per-study quantification, SPECT/CT fusion and cardiac.

## What's new in 0.22 — list marks, per-series download, PACS search and 3D cutting

- **Marks in the study list**, next to the patient's name (like the ✎ for comments): **⌛ report in
  draft**, **✔ signed report**, **✔↻ amended report** and **▦ saved film**, each explained on hover.
- **A study that is still downloading**: the series that have not arrived yet show up in the left strip,
  **lighter**, as "queued", "downloading now" or "skipped" — the way Weasis does it. Right click one of
  them: **Do not download this series** (or cancel the whole study). For that, downloading is now done
  **series by series**: the program asks the PACS for the series list and fetches one at a time, so you
  can drop one in the middle. When the PACS does not answer at series level it keeps fetching the whole
  study.
- **PACS search**: the **Search** button turns into **Stop** while the search runs — the C-FIND is
  aborted and whatever arrived stays on screen. **Modality** accepts more than one (type `CT, MR`).
  Besides the ready-made periods there are now **Exact date…** and **Range…** with a calendar. And the
  **"on this computer"** status (yes / partial) now also appears **for each series**.
- **3D**: a new **Surface** mode beside VR, MIP, MinIP and average — first hit on the threshold, with
  the exact crossing interpolated and the normal computed at that point, so the outline comes out
  smooth. And a **Cut…** button: from the **3D cursor** (or the middle of the volume) it keeps only what
  is behind, in front, to the right, to the left, above or below — the cut face is drawn flat, like a
  real cut. It works for VR and MIP too, and the volume still rotates normally.

## What's new in 0.21 — six features at once

- **Correct DICOM tags**: wrong name, wrong side, wrong view, wrong date typed on the device. Right
  click on the image (DICOM information → **Correct**) or on the study list. The program saves a
  **corrected copy** with new UIDs and a reference to the source image — **the original study is never
  altered**. Series/image fixes stay in the same study; patient fixes create a new study.
- **Sharpen and smooth filters**: three sharpening levels (unsharp mask) and two smoothing levels,
  applied **to the image values**, before windowing. The chosen filter follows the image into the film,
  the PDF, the exported images and the **HTML viewer** (Filter button, key S).
- **Monitor GSDF calibration** (DICOM PS3.14): enter your monitor's black, white and gamma and the
  program builds the table that makes the gray steps **perceptually equal**. It shows the deviation
  before and after (on an ordinary monitor it drops from ~65% to ~5%) and comes with four test
  patterns — 16 steps with a 5% patch, a ramp, contrast near black and white, and line pairs —
  including full screen. The calibration is **per monitor**.
- **3D surface and STL**: from a segmentation you already made or from a density range (bone, cortical
  bone, skin, metal). The mesh comes out of *surface nets* — closed and smooth, no blocky look — with
  largest-piece-only, reduce and smooth options, and writes a **binary STL** for 3D printing or
  planning.
- **DSA (digital subtraction)**: mask from a chosen frame or the average of the first three,
  **logarithmic** subtraction (the one that really removes bone) or linear, inversion, and a **mask
  shift** with arrows to remove the motion ghost.
- **4D cardiac**: series with the same slices repeated across phases are recognised on their own (by
  position, with no tag needed). Scrolling now moves **through the slices without leaving the phase**;
  the phase cine plays the cycle **at a fixed slice**; you can **compare two phases side by side**
  scrolling together; and MPR/3D builds the volume **of the phase you are on**.

## What's new in 0.20.1 — print servers as a table

The server list became a **table like the DICOM nodes one**, with a **tick box to turn each server on or
off** in the first column and the columns that matter: name, AE Title, port, who it accepts, what it does
on arrival, sheet template, whether it stores in the database and its status (*Receiving*, *Off* or the
port error). There is also **Test (C-ECHO)**, which calls the server itself to check that the port is open
and answering. Ticking takes effect when you click OK.

## What's new in 0.20 — printing on its own: several servers, rules, a logo and automatic ultrasound films

- **A Prints button on the home screen** and a window just for this (**Print settings**) with tabs for
  servers, destinations, rules, sheet templates and automatic film building.
- **Several print servers at once**: one AE and port per device or per area, each with its own fixed
  destination, its own sheet template and its own choice of storing sheets in the database. The list
  shows which server each job arrived on.
- **Forwarding rules**: *when* — server, sending AE (accepts `MG*`), label text, film size, number of
  sheets and a time range (including one that crosses midnight); *then* — destination and template.
  They are checked in order, and a rule can **let the next ones run**, so one job can be saved as PDF
  *and* printed on film. With no rule at all, nothing leaves on its own.
- **Sheet templates with a logo**: logo, clinic name, second line, what to show (patient, date, device),
  footer, film or paper background, margins — with a **live preview** in the editor. Either keep the
  sheet as it came or **rebuild it with our own grid** (we keep each image box separately, so 2×2, 3×3…
  are all possible). It applies to PDF, the computer's printer and the DICOM printer.
- **Identifying the patient is easier**: the program lists **studies in the database from the same
  device and time** and one click fills in name and ID; with Tesseract installed, an **OCR** button
  tries to read the header burned into the sheet.
- **Automatic ultrasound films**: ultrasound sends images by C-STORE, not by printing — now, a few
  seconds after the study stops arriving, the program builds the film in the layout you chose and leaves
  it ready in the print list, or forwards it straight away.

## What's new in 0.19 — the program as a DICOM printer

Ipê now **receives films from the modalities** (CT, MR, MG, US) as if it were a film printer,
keeps them in a **print list**, and lets you forward each job wherever you want.

- **Turn it on** under Network → DICOM network → **DICOM printer**, then set the AE, IP and port shown
  there on the modality (default **11113**: film printers normally use 104, but the program never runs
  as administrator and on Linux ports below 1024 require that; almost every modality accepts another
  port).
- **What arrives** is the finished sheet: the grid (`STANDARD\2,2`, `ROW`, `COL`), film size,
  orientation, polarity, requested true size in mm and the pixels of every image box, stored **exactly
  as they came**. The printer status (N-GET) is answered, which many modalities ask for before sending
  the first image.
- **Patient name and ID do not come**: DICOM printing doesn't carry them (they are burned into the
  pixels). When the modality writes something in the **film session label** or Owner ID the program
  picks it up; otherwise you type it with **“Identify patient”**.
- **Print list (Ctrl+Shift+P)**: received films and the ones **built here in the composer** live in the
  same list, with a sheet-by-sheet preview, the film parameters and the status of each job.
- **Every sheet also becomes a study** in the database (Secondary Capture), so you can open it in the
  viewer like any other.
- **Send to…**: one job or many at once — **PDF in a folder**, the **computer's printer**, a **DICOM
  printer** (replayed *as it came*: same grid, same film size, box by box) or **PNG/JPEG images in a
  folder**. Nothing leaves on its own unless you pick a fixed destination under “On arrival”.

## What's new in 0.18.2 — edit protocols from the step list

In the mammography bar, **"Edit protocols…" is no longer a separate button: it is now the last line of the
step list** (after a separator). Choosing it opens the editor and **does not change the step you are on**.

## What's new in 0.18.1

The blanked implant no longer has a jagged edge: the implant is found on a reduced image (fast), but the
border is now **redone at full resolution** — in a narrow band around the coarse contour each pixel is
decided by its own value, with the threshold halfway between silicone and neighbouring tissue, followed by
a majority filter. The contour matches the real one to within a pixel. The blanked area is also always the
middle grey of the window actually on screen.

## What's new in 0.18

**Blank implant, rebuilt**: it used to look for the implant by density, which fails on real studies because
a dense breast is bright too. It now looks for the **lack of texture** — the silicone is a large, bright,
*smooth* area. If it still cannot find it, right-click inside the silicone → *Blank the implant from here*.

**The exported HTML viewer now does mammography**: a *Mammography* button lays CC and MLO of both breasts
side by side with the chest wall towards the centre and the tissue window; *Quadrant* (Q) zooms the
posterior-upper then the posterior-lower quadrant on all frames at once, anchored to the corner; *Breast
window* redoes the window on the tissue alone. Side, view, breast box, chest-wall side and tissue window are
computed at export time and travel with the file. The exported viewer is written in the language in use.

## What's new in 0.17.2

**Blank implant** (mammography bar, Alt+I): the implant is shown as a flat, textureless area — only the
capsule line remains — and the window is computed on the breast tissue alone, the way mammography units
present a prosthesis. It applies to every frame at once and never changes the file. Quadrant zoom now has
two steps instead of four: posterior and upper → posterior and lower → whole image.

## What's new in 0.17

**This computer's database folder** can now be changed from inside the program (right-click *This
computer's database* in the Locations panel, or *Settings → Change this computer's database folder…*); it
asks whether to **move** the database and the files or **just point** to the new folder, and remembers the
choice.

**Mammography:** zoom and pan are now **synchronized between frames** by anatomical position — the other
breast is mirrored, and it holds across 2D, tomosynthesis and the recombined image. Quadrant zoom follows
the breast instead of the screen, in four steps: **posterior and upper → posterior and lower → anterior and
upper → anterior and lower → whole image**, and the quadrant is **anchored to the corner**, so the chest
wall stays on the side of the screen it was already on and the two breasts stay mirrored. Scrolling from 2D into the tomo slices no longer jumps, and
*LE ⇄ Recomb.* keeps the quadrant. The step name is on the left of the bar and both arrows on the right.
