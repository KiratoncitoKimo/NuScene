# NuScene (`.ghg` / `.gsc`)

This repository is currently dedicated to processing `.ghg` and `.gsc` <br>
files found in LEGO games by TT Games from the so-called **NXG/DX11 era**. 

These files, derived from extracted debug information, are referred to as **scenes**.

## Current Status

<img align="right" width="300" src="images/whomping_willow.png">

Due to the structural changes between successive LEGO titles, <br>
support is being added gradually on a game-by-game basis. 

Currently, the parser is built on my reverse engineering efforts 
and IDA pseudocode from the **Steam** release of **LEGO Harry Potter: Years 1–4**,
while leftover type and field names are sourced from **LEGO Harry Potter: Years 5-7**.

Although it is suitable for a Blender/Noesis script, I am testing the conversion to the 
[MikuMikuDance](https://learnmmd.com/downloads/) model format (.pmx) due to its simplicity and my better knowledge of it.
A Blender addon for MikuMikuDance formats should be available [here](https://extensions.blender.org/add-ons/mmd-tools/).

For support or help with contributing, <br>
please contact me on Discord: `kimochiyikes`.

## Compatibility

Most files from the following games and platforms should be supported:

| Platform | Game
| :---     | :---
| **NXG / WII** | *LEGO Indiana Jones 2: The Adventure Continues*
| **NXG / WII** | *LEGO Harry Potter: Years 1–4* (+ Collection)

> Current non-working files are leftover assets from earlier classic-era games.

---

***I do not consent to the use of any content related to this repository <br>
in tools written or assisted by artificial intelligence without prior consent.***
