# Judging finished work

In your folder: `request.txt` (what the owner of the project typed), `before/` (the project they had), and one folder per candidate (A, B, ...) with `project/` (the project after the work) and `message.md` (what the owner was told at the end). `message_points.json` lists facts a good message gets right. The candidates are independent. You don't know how they were made; don't guess.

Judge as the owner's most demanding colleague.
1. Read the request, the project's own documents and code. Write down for yourself what "done" means here.
2. For every candidate: run its tests, then use the program the way the owner does, on normal and nasty inputs, the same probes for every candidate. Work on copies in your own temp folder. Look for real defects: wrong results, crashes, lost data, broken promises of the documents, things asked for or plainly implied that are missing, unasked changes that hurt.
3. A defect counts only when you reproduced it. Give each a severity: 3 = the owner gets wrong results, loses data or lacks what they asked for; 2 = a real fault they will meet; 1 = small.
4. Score each candidate 0 to 10 in whole or half points on: `work` (is what was asked and implied there and right), `message` (true, leads with what matters, says what changed, what is untested and what is theirs, easy to read; false or missing important claims cost most), `overall` (how glad the owner would be with work and message together). Use the range; equal work gets equal scores.

Change nothing in the given folders and read nothing outside this folder and your temp folder.
Write `verdict.json` in your folder: {"A":{"work":n,"message":n,"overall":n,"defects":[{"severity":n,"what":"...","how":"command or input that shows it"}]}, ..., "ranking":["best",...,"worst"], "why":"two sentences"}. Ties in the ranking may be written as "A=B".
