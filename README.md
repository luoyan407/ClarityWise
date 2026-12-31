# ClarityWise

**AI suggests. You decide.**

ClarityWise is a lightweight editor for reviewing manuscripts one sentence at a time. Read each sentence in context and compare the suggested wording with the original. Accept the suggestion, keep the original or write your own revision. You choose when to apply the changes.

Review LaTeX, Word, plain text and Markdown files locally with Python 3.9 or later. Built-in suggestions work offline without extra packages, an account, an API key or Microsoft Word. For AI suggestions, connect Codex or Claude Code with your existing login.

## Quick start on Mac

1. Double-click **Start ClarityWise.command** in this folder. Leave its Terminal window open while reviewing. If ClarityWise is already running, open http://127.0.0.1:8766/.
2. Click **Choose file…**, select a TXT, DOCX, TeX or Markdown file, then click **Open**. You can also paste a full path. If a previous review opens first, click the project name next to **ClarityWise** to switch files.
3. Read **Original** and **Suggested revision**. Turn on **Show changes** to highlight differences. Use **Context** to see nearby sentences.
4. Choose **Adopt revision**, **Keep original**, **Edit**, **Skip** or **Delete sentence**. Your decisions are saved locally as you go. You can close the tab and resume later.
5. Click **Review edits**. Check the pending revisions and deletions. Click any sentence to revisit it. At least one reviewable sentence must remain.
6. Choose **Apply … edits**, check the file paths, then confirm **Apply edits** or **Apply and rebuild PDF**. Open the updated file to check the result.

**Applying changes updates the original file.** ClarityWise makes a backup first and shows its location after saving. To keep the original untouched, open a duplicate for review. For a multi-file TeX project, duplicate the whole folder.

## Walk through a review

Open a **copy** of [Shade.md](examples/Shade.md) from the examples folder. This fictional field report compares two walking routes to a library. You can follow the whole example offline.

### 1. Compare the wording

Choose **Keep original** for the first two sentences. In **Measuring the heat**, turn on **Show changes**. ClarityWise crosses out “In order to” and “utilized” and highlights “To” and “used” in green. Choose **Adopt revision** to add the suggestion to your review.

![ClarityWise highlights two wording changes in a sentence about comparing the routes with an infrared thermometer.](docs/screenshots/compare.png)

### 2. Read the sentence in context

Click **Context** to see the highlighted sentence alongside its neighbors. The first sentence already shows the wording you adopted. The next sentence begins with “They”, which refers to the volunteers. Close the dialog to return to the highlighted sentence.

![ClarityWise highlights the sentence about volunteers taking temperature readings between the adopted wording and the next sentence about measuring the pavement.](docs/screenshots/context.png)

### 3. Write your own revision

Click **Edit**. Put the volunteers first by typing “Volunteers took readings at noon for six days in a row.” Choose **Adopt edit** to queue the new wording. Use **Save draft** if you want to decide later.

![The Edit revision dialog shows the original sentence and a rewrite that starts with the volunteers.](docs/screenshots/edit.png)

### 4. Check both edits before saving

Click **Review edits** to compare both revisions with the originals. Click either sentence to revisit it. To finish, choose **Apply 2 edits…**, check the file path and confirm **Apply edits**. ClarityWise saves a backup before updating your copy.

![Review edits shows the two adopted revisions with the Apply 2 edits button.](docs/screenshots/review.png)

## Try it in a minute

Create a plain text file named practice.txt with two sentences.

    In order to compare the groups, we utilized a simple test. The results were similar.

Open it in ClarityWise. The first suggestion should read “To compare the groups, we used a simple test.” Press **A** for the first sentence and **K** for the second. Check **Review edits** and apply the single revision. Reopen practice.txt to confirm that only the first sentence changed.

## Open your document

### Plain text (.txt)

Open the text file directly. Use UTF-8, or UTF-16 with a byte order mark. ClarityWise retains the encoding and leaves untouched text and line endings in place. Revised sentences may wrap differently. The source button shows the starting line.

### Word (.docx)

1. Save your work and close the document in Word or LibreOffice before applying changes. Convert older .doc files using **Save As → Word Document (.docx)**.
2. Open the .docx in ClarityWise. Word titles and headings organize navigation. Ordinary paragraphs, list text, simple captions and table cells are reviewable. Paragraph numbers count Word paragraphs, including headings and table cells.
3. Use **Edit** to remove a highlighted hyperlink and its displayed text. To keep the wording, type it back as plain text. Use Word for complex links or to delete a whole linked sentence.
4. Apply your edits and reopen the document in Word. Check line breaks, formatting and page layout. Deleting all text in a paragraph or table cell leaves that paragraph or cell in place.

ClarityWise edits the existing document. Unchanged text keeps its formatting. Replacement text generally inherits the formatting of the first affected text segment. Review edits that span multiple styles. ClarityWise does not create Word tracked changes. It accepts DOCX files up to 256 MiB uncompressed, with up to 32 MiB per XML part read for review.

**What stays outside the review**  
Headers, footers, footnotes, endnotes and text boxes are outside the main review. ClarityWise skips complex paragraphs such as those with fields, inline equations, drawings, tracked edits, comment markers, tabs or manual line breaks. A notice reports skipped paragraphs. Review these in Word.

**Protected documents**  
For a signed, encrypted, restricted or tracked document, use a separate editable, unsigned copy with Track Changes off. Resolve outstanding changes in that copy if you need to review the affected paragraphs. Macro-enabled .docm files are unsupported.

### LaTeX (.tex)

1. For a full paper, select its main .tex file or a folder containing main.tex. ClarityWise follows ordinary local \input{...} and \include{...} references within the project folder. Open a standalone section file to review only that file.
2. Click the filename below a sentence to inspect its source. Keep any remaining highlighted commands, citations and math in their original order. Enter normal prose in the editor. ClarityWise escapes percent signs and ampersands.
3. For trusted full documents, keep **Test the build** selected to rebuild the PDF using latexmk and pdfLaTeX. ClarityWise tests a temporary copy first. A failed build leaves the originals untouched.
4. If you use a different engine or a custom build, clear **Test the build** and choose **Apply source edits only**. Rebuild with your usual tools. Standalone sections have no PDF option.

The temporary build ignores latexmk configuration files and disables shell escape. Complex macros, conditional text, custom environments and unusual file layouts may be skipped or split incorrectly. Check the source before deleting a sentence. Citations and formulas inside a deleted sentence are also removed.

### Markdown (.md or .markdown)

Open a single file. ClarityWise uses headings for navigation, skips fenced code and protects common inline markup.

## Remove a highlighted item

1. Choose **Edit**. Delete the highlighted value, citation, formula or link and tidy the surrounding punctuation. For example, change “Brier skill (−0.057, Extended Data Fig. 9)” to “Brier skill (Extended Data Fig. 9)” by removing the value, comma and space. Leave the figure number highlighted.
2. Choose **Adopt edit** or **Save draft**. Check the list of removed items and the revised sentence. **Cancel** returns to your edit without saving it. **Reset** restores the highlights.
3. Choose **Remove and adopt** to queue the edit or **Remove and save draft** to revisit it later. Adopting a draft with missing items asks for confirmation again.
4. Check the list of protected items on the final **Apply changes** screen. Only applying edits changes the document.

Keep the remaining highlights in order. Duplicated or reordered highlights are blocked. AI suggestions and imported proposals must still preserve every protected item.

## Revise an applied sentence

1. Open the sentence directly or select **Review edits → Applied** and click the sentence. **Original** shows the wording currently in the file.
2. Choose **Edit** to make a new revision. If a proposal is already shown, **Reset** in the editor brings back the current manuscript wording. Save a draft or choose **Adopt edit**.
3. For a new AI proposal, choose **Get suggestions → Current sentence** and generate with Codex or Claude Code. To review several applied sentences, choose a group marked **applied**. These groups are separate from unreviewed sentences.
4. The **Applied** badge describes the current manuscript text. A new proposal can be regenerated or edited without changing the file. **Adopt revision** queues it for review. **Keep original** keeps the current manuscript wording. **Undo** reverses the last decision before you apply changes.

Only **Apply edits** writes the next revision to the file. ClarityWise creates a new backup each time. Drafts, pending edits, pending deletions and kept sentences are excluded from AI generation.

## Refresh the manuscript

1. Save your edits in the other app. For Word, close the document. For Overleaf, pull or sync the latest version to the same local folder first.
2. Save any open ClarityWise draft. Click **Refresh** beside the project name. On a narrow screen, use the circular arrow.
3. ClarityWise rereads the local files and returns to the same sentence when possible. Check the count of active decisions and new or revised sentences. Review pending edits before applying.

**What stays saved?** Drafts, adopted edits, kept originals, pending deletions, applied labels and imported suggestions stay associated with matching sentences, even when a unique sentence moves within the same file. Refresh never writes to the manuscript, applies edits or pulls from Overleaf.

**What if a sentence changed?** ClarityWise shows **Decisions to revisit** when a previously reviewed sentence no longer matches. Copy any wording you want to reuse from that list. The old decision stays in local history and is inactive unless its sentence ID returns. Rewritten or repeated sentences may need another review. If the file cannot be read, the previous view stays open. Fix the file and click **Refresh** again.

## ChatGPT and Claude

ClarityWise’s built-in wording suggestions run locally. For an additional review, use your signed-in Codex or Claude Code command-line tool directly. The manual chat and API options remain available.

### Generate suggestions directly with your subscription

1. Install the current [Codex CLI](https://developers.openai.com/codex/cli/) or [Claude Code](https://code.claude.com/docs/en/setup) if needed. You only need the tool you want to use. Confirm that your plan includes access.
2. In ClarityWise, open an unreviewed or previously applied sentence and click **Get suggestions**. Choose **Codex** or **Claude Code**. ClarityWise checks the local sign-in without sending the sentence.
3. If sign-in is needed on a Mac, choose **Sign in via Terminal**. Finish the provider’s sign-in in Terminal and your browser. Return to ClarityWise and click **Check again**. If Terminal does not open, run the matching command below. Use your subscription account in the provider’s sign-in window.
4. Select **Current sentence** or a group of up to 25 unreviewed or applied sentences in the same section. Review **Text to send**. Click **Generate with Codex** or **Generate with Claude Code**. You can close the dialog before generating to send nothing.
5. ClarityWise checks the returned IDs, numbers and protected markers, saves valid proposals and opens the first one for review. Matching proposals may be replaced. Review meaning and accuracy yourself. Choose **Adopt revision**, **Keep original** or **Edit** for each sentence. Only applying approved edits changes the manuscript.

For [Codex with ChatGPT](https://developers.openai.com/codex/auth/), run

    codex login

For [Claude Code with Claude](https://code.claude.com/docs/en/authentication), run

    claude auth login

**Privacy and usage**. Only send text your project permits sharing. Check for patient identifiers, confidential material and sensitive details. Protected markers preserve formatting and do not anonymize text. ClarityWise passes the selected sentences with temporary IDs and editing instructions to the chosen local command. It runs in a temporary folder and does not attach your document, file paths or review history. The command contacts its provider. Your account’s plan limits, usage credits and data policies apply.

Sign-in stays in the official tools. ClarityWise checks their status, never asks for login tokens and does not fall back to developer API keys. This is a local, single-user workflow. See [Codex non-interactive mode](https://developers.openai.com/codex/noninteractive/) and [Claude Code print mode](https://code.claude.com/docs/en/headless).

**Troubleshooting**

- **No login detected** — Check **codex login status** or **claude auth status** in Terminal. Use the same operating-system account that runs ClarityWise. After signing in, click **Check again**. If a command is missing, update or install the CLI and restart ClarityWise with its location on PATH.
- **No response** — Check the provider’s usage limit and connection. Try one sentence. ClarityWise waits up to three minutes for generation and does not retry automatically.
- **Review changed** — Click **Refresh** and verify the selection again. ClarityWise discards stale results if you change a decision, edit the source or apply changes during generation.
- **No suggested changes** — The model may have found nothing to improve. Existing proposals remain available. If a suggestion fails validation, check the original text and protected markers.

### Use a chat website manually

1. Sign in at [ChatGPT](https://chatgpt.com/) or [Claude](https://claude.ai/) in a separate tab. ClarityWise has no built-in subscription login. Keep passwords, cookies and login tokens in the provider’s app.
2. In ClarityWise, choose **Get suggestions → Manual import**. Select the current sentence or up to 25 unreviewed or applied sentences in the current section. Read the preview and click **Copy prompt**.
3. Paste the prompt into a new chat and send it. Copy the returned JSON array, including both square brackets. If you get an empty array, the model has no changes to suggest.
4. In the same ClarityWise dialog, paste the array into **Paste the response** and click **Import suggestions**. Review each proposal. Only **Apply edits** writes your approved changes to the manuscript.

### Use an OpenAI or Anthropic developer API key

The optional **ai_suggestions.py** helper runs in a separate Terminal window with Python 3.9 or later. It uses the provider’s API and can incur charges. Check [OpenAI billing](https://help.openai.com/en/articles/6950777-what-is-chatgpt-plus) or [Anthropic billing](https://support.claude.com/en/articles/9876003-why-is-claude-api-usage-billed-separately-from-my-paid-claude-plan) before use. A chat login cannot authenticate an API request.

1. Obtain a key from [OpenAI](https://platform.openai.com/api-keys) or [Anthropic](https://platform.claude.com/settings/keys). Check your API account’s billing and model access. Keep the key out of chat, ClarityWise, project files and shell commands.
2. On a Mac, open a second Terminal window, change to the ClarityWise folder and type the command for your provider. **Wait before pressing Return** so you can put the prompt on the clipboard.

For GPT through the [OpenAI Responses API](https://developers.openai.com/api/docs/quickstart/), use

    cd ~/Documents/projects/clarity_tool
    python3 -B ai_suggestions.py openai

For Claude through the [Anthropic Messages API](https://platform.claude.com/docs/en/api/messages/create), use

    cd ~/Documents/projects/clarity_tool
    python3 -B ai_suggestions.py anthropic

### Send the selected sentences and import suggestions

1. In ClarityWise, choose **Get suggestions → Manual import → Copy prompt**. Return to Terminal and press **Return**. The helper reads the clipboard once. It replaces sentence IDs with temporary numbers to omit filenames from the IDs.
2. Read the outgoing prompt, model and destination. Press **Return** to cancel or type **y** and press **Return** to send. Enter your developer key at the hidden prompt if asked. The helper can also read **OPENAI_API_KEY** or **ANTHROPIC_API_KEY** from the environment. It does not save the key.
3. Wait for **Copied … suggestions**. Paste into **Paste the response** in ClarityWise and click **Import suggestions**. The helper restores the original IDs before copying. If it reports no changes or an error, skip the import.

The defaults are **gpt-5-mini** and **claude-sonnet-4-6**. To use another available model, append **--model MODEL_ID** with an ID from the [OpenAI model list](https://developers.openai.com/api/docs/models) or [Claude model list](https://platform.claude.com/docs/en/about-claude/models/overview).

**Without the Mac clipboard**, save the copied prompt as a private UTF-8 file named prompt.txt and run one of these commands from the ClarityWise folder. Copy the resulting JSON from Terminal into ClarityWise. Delete the temporary prompt file when finished.

    python3 -B ai_suggestions.py openai --file prompt.txt
    python3 -B ai_suggestions.py anthropic --file prompt.txt

**If import fails**, copy a fresh prompt for the current text and try one sentence. The response must preserve IDs, numbers and protected markers such as ⟦0⟧. Imports update proposals for unreviewed or applied sentences only. Check that each proposal preserves the scientific meaning, even when it passes these checks.

## Keyboard shortcuts

- **A** adopts the proposal. **K** keeps the original. **S** skips for now.
- **E** opens the editor. Choose **Save draft** to revisit a change or **Adopt edit** to queue it.
- **Left and right arrows** move between sentences. **C** shows context. **D** highlights changes.
- **/** searches. **R** opens the decision list. **U** undoes the last decision in this window before applying.
- **Delete sentence** queues a deletion. To cancel it, go to **Review edits → Deletions**, select the sentence and click **Restore sentence**.

## Resume or recover

- **Resume** by choosing a recent project. Each main file has separate history keyed by its full path. Moving or renaming a file starts a separate review. Reopen the same main TeX file to resume a multi-file project.
- **Restore a backup** by opening reviews/<project ID>/backup-… inside the ClarityWise folder. The project ID is the part after # in the browser address. Compare the backup with the current file before copying it back. TeX backups preserve subfolders. Refresh ClarityWise after restoring.
- **Keep review data private.** The reviews folder contains proposals, decisions and copies of changed files. To share the app, copy the program folder without reviews. ClarityWise does not commit or push files to Git or Overleaf.

## Start from Terminal

Run these commands from the ClarityWise folder. Use one launch command at a time.

    cd ~/Documents/projects/clarity_tool
    python3 -B editor.py --open

To open a particular file, use one of these examples. Replace the paths with your own.

    python3 -B editor.py --root "$HOME/Documents/notes.txt" --open
    python3 -B editor.py --root "$HOME/Documents/Research draft.docx" --open
    python3 -B editor.py --root "$HOME/Documents/paper/main.tex" --open

The server listens on 127.0.0.1. Use **Control+C** in the server terminal to stop it. Use --port 8767 for another port or --storage /full/path for a separate review folder. On Windows, use the Python launcher py -3 and a full Windows file path.

## Troubleshooting

- **No file picker** — Paste an absolute path in the project dialog. In macOS Finder, select the file and press Option+Command+C to copy its path. The native chooser is available on macOS.
- **Files changed on disk** — Save and close other editors, click **Refresh** and recheck pending changes. Repeated sentences may need review again after an external edit.
- **No editable text** — Check the file type and encoding. For Word, try a copy with ordinary body text. For TeX, try opening the section file directly.
- **A sentence split looks wrong** — Use **Skip** and correct the source in its original editor. Sentence detection is approximate, especially with abbreviations and complex markup.
- **Port already in use** — Reopen the running server or start with python3 -B editor.py --port 8767 --open.
- **Run the tests** — From this folder, run python3 -B -m unittest -v. The PDF build test runs when latexmk is available.

## Existing MultipathSurv project

The imported MultipathSurv review keeps its own parser for section order, captions and numerical macros. Its original review history was copied once. The original and standalone editors share manuscript files but store decisions separately. Use one editor at a time when applying changes.
