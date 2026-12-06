---
name: miplib-instances
description: How the problem behind a MIPLIB instance is traced to the source that defines it
applies: miplib
---
- The workflow fetches the instance page. The page names the submitter, describes the application in a sentence and
  cites its publication in a BibTeX Reference block; the workflow searches the title of every cited entry and resolves
  each DOI to its open copies.
- The page's description is a clue, not a definition: the problem is defined by the cited publication or another
  document that states the application's problem.
- Instances that share a name prefix or a submitter come from the same publication. Instances from MIPLIB 2003 and
  2010 often cite a ZIB report or a workshop paper, which ZIB-Opus or the authors' pages hold.
- When the page cites nothing, search with the application its description names and the submitter's name, and with
  the problem class the instance's name suggests.
- An instance built from a competition data set (nurse rostering, course timetabling, project scheduling) is defined by
  the competition's problem specification; search for the competition by name.
