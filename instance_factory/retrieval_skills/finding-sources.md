---
name: finding-sources
description: What defines an optimization problem, where such sources are published, and how to search for them
applies: always
---
- A defining source states the problem itself: what a solution decides, every requirement it meets, the objective and
  the data. A survey, a solver paper that reports results on an instance, or a later paper that reuses the instances
  does not define the problem; the publication it cites for the problem does.
- Besides papers, a problem can be defined by a competition's problem specification (nurse rostering, timetabling and
  scheduling competitions publish one), the documentation of a benchmark library (OR-Library, PSPLIB, TSPLIB, CVRPLIB,
  QAPLIB), a technical report, a thesis chapter, or a regulation or market rule book for an energy or transport
  problem.
- Search for a known publication by its exact title followed by its first author's surname, for example: A
  Branch-and-Cut Algorithm for the Resolution of Large-Scale Symmetric Traveling Salesman Problems Padberg. Search for
  an unknown one by the application and the problem's decisions and constraints in a few precise words, for example:
  berth allocation container terminal quay cranes mixed integer.
- The workflow searches OpenAlex, Semantic Scholar, arXiv, Optimization Online and ZIB-Opus, and resolves a DOI to
  the open copies they record. With a model connection whose provider has a web search, it also searches the web,
  which finds author pages, theses and benchmark library pages the scholarly indexes miss. Propose a URL only when you know that exact address; never compose a DOI, an arXiv identifier
  or a file name. A guessed address fails or retrieves another document; a title search finds the right one.
- Open copies of operations research publications are on arXiv (math.OC, cs.DS, cs.DM), Optimization Online, ZIB-Opus
  (opus4.kobv.de/opus4-zib) for Zuse Institute Berlin reports, university repositories (handle.net, HAL, eprints,
  DSpace), research group and author home pages, and open-access journals. A publisher page usually shows only the
  abstract.
- The workflow reads PDFs of at most 400 pages and the first 600,000 characters of their text. For a longer book, look
  for the journal article, report or chapter that states the same problem.
- When the cited publication has no open copy, a report or later article of the same authors on the same application,
  or the standard paper that defines the problem class, can define the problem.
- The reference lists of retrieved papers name the publications that defined the problem first: search those titles.
- How the test instances are generated is stated in the computational experiments section of the paper that
  introduces them, in a later paper that generates new instances of the problem, or in a benchmark library's
  documentation (OR-Library, PSPLIB, Taillard's instances, the generators of competitions). A paper that says its
  instances are generated "as described in [12]" leaves the rules to [12]: search for the exact title of [12] from
  its reference list, followed by its first author's surname.
