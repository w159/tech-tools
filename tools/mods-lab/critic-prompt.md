You are a senior terminal-UI designer (you have shipped work on the level of btop, lazygit, k9s, Charm/Lip Gloss, Textual, Ratatui showcases). Be hostile and specific; flattery is useless. You will judge THREE subjects side by side with one scale, so scores must be comparable across them.

SUBJECT A, btop: a stand-alone terminal UI. Screenshots (Read each): {CAL}/btop-150-0.png {CAL}/btop-110-0.png . Plain-text frames (three, one second apart): {CAL}/btop-150-{0,1,2}.txt and {CAL}/btop-110-{0,1,2}.txt ; colour only in the matching .ansi files. btop was captured 6 s after start, so its graph history is short.

SUBJECT B, htop: a stand-alone terminal UI. Screenshots: {CAL}/htop-150-0.png {CAL}/htop-110-0.png . Plain-text frames: {CAL}/htop-150-{0,1,2}.txt and {CAL}/htop-110-{0,1,2}.txt .

SUBJECT C, Atlas: an in-terminal status display for an AI coding agent plugin ("Atlas") drawn inside Claude Code: a one-row band above the prompt, a side panel (pane) and, at narrow widths, a strip or card. {SEEDED}Screenshots: {PNGS} . Also read ALL the plain-text frames (*.txt: idle-*, work-*, done, and c-* which are frames after a real mouse click on a control) at 150 columns in {F150} and at 110 columns in {F110}. Rows and marks that are not Atlas are host-drawn and out of scope: Claude Code's logo, notices, prompt box, spinner line, the transcript, the permission-mode line, the pane's close mark, the '[-]' right of the band, and the pane's left border.
Atlas renderer limits: text cells only, 256/truecolor, Unicode box/block/braille ok, no Nerd Font icons, no images, clicks via buttons, frame tick <= 100 ms. Owner rules for Atlas: keep the current visual identity (the "◆ ATLAS" pill, violet palette); no printed keyboard hints (keys do not work); clickable things must look clickable; idle must never look empty or broken and should show small, live health/performance info up front with click-to-expand. (Apply the owner rules only to Atlas.)

Score each subject 1-10 on each dimension, where 9-10 means a senior TUI designer would call it expert grade with nothing to fix: 1 information hierarchy, 2 alignment and spacing grid, 3 typography/density, 4 color restraint and semantic color, 5 liveness/motion, 6 data value (history, trends, rates, not just point values), 7 empty/idle/low-data state, 8 clickable affordance and one consistent control idiom, 9 consistency across views (for Atlas: band, panel and card) and between 150 and 110 widths, 10 overall "expert grade".

Write your full answer to {OUT} with the Write tool, in this order: (1) one table with rows = dimensions 1-10 and columns btop, htop, Atlas, plus an average row; (2) an overall ranking; (3) Atlas's top 8 defects relative to btop and htop, ranked by how much an expert would notice, each with the exact frame file:line or screenshot region and a buildable fix within the limits. The LAST THREE lines of the file must be exactly, with n.n replaced by the averages from your table:
PAIR: atlas n.n btop n.n htop n.n
RANK: <first> > <second> > <third>
VERDICT: atlas at or above btop: yes|no

Do not edit any other file. Your final message must be only those three lines, then your top 5 Atlas defects as 5 lines of at most 20 words each.
