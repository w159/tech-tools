# Build loop: a finished product from one prompt

For a request that ends in something a person uses: an app, a page, a game, a command-line tool, a report. The first
version that runs is about half of the work. The other half is deciding what it should be before you write it, and
using it like its owner after. This loop takes longer than one pass on purpose. Bug fixes and changes to existing code
follow the default flow, not this.

## Contents

1. Decide what it is, before any code
2. Plan it as results
3. Build all of it
4. Use it like its owner
5. Look at it
6. Fix, then go round again
7. Fresh eyes
8. Deliver it from a clean folder

Throughout: let the owner follow it (last section).

## 1. Decide what it is, before any code

Write these down for yourself, short, in the first step:

- **Who opens it, and when.** Walk through the first minute, the tenth day, and the worst day. "Every day" means
  yesterday's unfinished work is there this morning. "Offline" means nothing loads from the network. "A folder of
  exports" means two exports overlap.
- **What done means**, 5 to 10 lines a user could check. Include what the prompt implies and does not say: what an empty
  start shows, what happens on reload, on bad input, on a phone, with the keyboard only, when storage is full or
  damaged, across midnight or sleep, with two windows open. Keep the ones that fit this product.
- **The parts that make it good** and not only correct. Name the two or three things its owner would miss in a plain
  version, and build those. Leave out what they would never touch.
- **How it works inside**: the data and the few rules that everything depends on, such as "the timer runs on clock time,
  not on ticks".
- **How it looks**, when it has a screen: one direction that comes from the subject, with its colors, type, spacing and
  the one element people will remember. If the same look would suit any other app, choose again. Default component
  styling, a purple gradient, and a grid of equal cards are signs that nothing was chosen.

Choose open points yourself, take the option most owners would want, and tell them in the final message. Ask only when a
wrong guess would waste the whole build.

## 2. Plan it as results

The todo list has 4 to 6 steps, each named by what is true when it ends. Using it, looking at it and delivering it are
steps of their own, never part of "build". For a game:

1. `[theory] Design the map, towers and enemy waves`
2. `[implement] Build the game with original art and sound`
3. `[verify] Play it through and tune the difficulty`
4. `[verify] Check mouse, keyboard, touch, phone width and offline`
5. `[verify] Fix what playing and the screenshots showed`
6. `[verify] Deliver the finished file from a clean folder`

## 3. Build all of it

Write the whole first version, every part of step 1 included. No placeholder, no dead button, no "coming soon". A
control that is on the screen works.

## 4. Use it like its owner

Drive the real thing with real input (clicks, keys, files, the command line), not by calling its functions. Do a whole
job from start to end, then try to break it.

| It is | Use it this way |
|---|---|
| An app or page | Do a day's work in it. Reload in the middle. Come back "tomorrow" with the clock moved. Keyboard only. Two windows. Damaged saved data. |
| A game | Play it to a win and to a loss. Then run scripted players of different skill through whole games, and tune until a careless one loses, a careful one wins, and no single choice always wins. |
| A tool or data report | Write awkward inputs before you look at your parser again: other formats, overlaps, real repeats that must stay, refunds, transfers, an empty file, a broken row. Work out the right totals a second way, without your own code, and compare. |
| A document | Check every number and name against its source. Read it once as the person who gets it. |

Keep the checks that are worth running again as tests when the product is a project; throw them away when it is one file.

## 5. Look at it

Take a screenshot of every screen and state, at about 1280 and 390 wide: empty, full, in use, error, finished. Save them
as files in `.atlas/.run/looks/`, numbered and named for what they show (`02-board-phone.png`): the owner follows the
work there, on the Atlas card. A picture that only you saw does not count. Open each
picture and write what is wrong with it: overlap, cut text, weak contrast, wasted space, uneven spacing, a phone layout
that is only the desktop squeezed, a look that drifted from step 1. No page errors and no sideways scroll. A picture you
did not open is not a check. When a command-line tool writes HTML, that file has a look too.

## 6. Fix, then go round again

Fix everything steps 4 and 5 found, then use and look again. Stop when a full round finds nothing you would fix if your
own name were on it. That usually takes two or three rounds. After four, stop and list what is left.

## 7. Fresh eyes

Dispatch one `atlas:verifier` (`SCOPE: verify/low`). Give it the user's prompt word for word, the file, and your list of
what done means, not your opinion of the result. Ask it to use the product and answer in this order: what is broken,
what a user would miss, whether the look is a choice or a template, what is clumsy. Ask for everything
in one report. Fix what it finds that is right, check the fixes yourself, then send it the same task once more with the
list of what you fixed, so it can record the verified finding that closes the work. Small wishes that turn up after
that go into the final message, not into another round.

## 8. Deliver it from a clean folder

Copy only what you hand over into an empty folder and open or run it from there, by its own README when it has one.
Remove your test files and leftovers. The final message, for a reader who saw nothing before it:

- what it is, where it is, and how to open it
- what it does, in the owner's words, and the choices you made for them
- what you checked and how, with numbers
- what you could not check, and the quick way for them to do it

## Let the owner follow it

They should never have to ask how it is going or what it looks like.

- As each step closes, send one line with the result or the decision, not the activity: `First full version written, now
  looking at every screen`, `Leftover tasks get a morning review; the timer runs on clock time`.
- On omp, show the first good screenshot of step 5 and the one after each round in your message as well, alone on its
  line: `<img src=".atlas/.run/looks/02-board-phone.png" alt="The board on a phone">`.
- Several products in one message are several jobs: on omp, one `task` each (`WHY: parallel`) with this file named in its
  brief, so they run side by side and you stay free to answer.
