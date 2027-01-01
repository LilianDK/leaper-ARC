# leaper-ARC

Maintain business partners, with sign-in through [app-portal](https://github.com/LilianDK/app-portal).

All signed-in users see a table of business partners and maintain it directly there. Admins define in the interface which attributes (columns)
exist. Look and technology follow [quackflow-F14](https://github.com/LilianDK/quackflow-F14).

```
Browser ──► leaper-ARC (FastAPI) ──► app-portal  /api/me   Who is signed in, with which role?
                  ├── SQLite file in the data folder       attributes, partners, shareholdings
                  ├── folder documents/                    documents uploaded up to 1.3.0
                  └── Langfuse (optional)                  one trace per change
```

## Roles

| Role in app-portal | View and maintain partners, groups, documents, graph, radar and notes (notes: change and delete only your own), export as Excel and YAML, read release notes | Manage attributes, manage topics of the radar, maintain release notes, change and delete all notes |
|---|---|---|
| `admin` | yes | yes |
| `user` (e.g. the user “test”) | yes | no |

leaper-ARC has no users or passwords of its own. It passes the session cookie `portal_session` on to `/api/me` of the portal
and takes over name and role. If the portal is not reachable, nobody gets in.

**Requirement:** Portal and leaper-ARC must be reachable under **the same host name**, e.g. `https://apps.example.com/` and
`https://apps.example.com/leaper/`. The portal sets its cookie only for its own host. If leaper-ARC is on a separate
subdomain, the browser does not send the cookie, and the portal would have to set it for the shared domain.
If the app runs under a subpath, the proxy must remove it as with quackflow.

Only the user with the user name `admin` and the role `admin` may delete business partners. Other admins cannot.
The same applies to deleting people in the “Review” tab.

## Languages

The interface is available in German and English. The button in the header shows the language you can switch to (“EN” or “DE”). The browser remembers
the choice; without one, the app starts in German. Switching keeps everything that has been typed.

- The switch covers the interface, the messages of the server, dates and the release notes delivered with the app.
- Attribute names, selection values, topics of the radar, notes and all other entries stay as people wrote them. The Excel and YAML exports stay in German.
- The radar compares German keywords, whatever language is selected.
- Entries people write stay in the language they were written in. In the other ARC and F14 applications the connected language model translates them in both directions. leaper-ARC has no language model and no access to the outside, so there is nothing that could translate.

German is the language in the code. The English texts are in `app/static/js/lang-en.js` (German text → English text), and `app/static/js/lang.js`
applies them to the page. Elements with `translate="no"` are never translated. `tests/test_lang.py` fails if a text of the page or a message of the
server has no English version.

## Attributes

Types: text, number, date, yes/no, selection, multiple selection, links and people, each also as a mandatory field.

“Links” takes any number of entries per partner, each made up of a label and an address, like the existing attribute **OPID**.
If the label is missing, the end of the link is used.

“People” takes any number of names with an e-mail address per partner. The attributes **Ansprechpartner** (contact persons) and **Interne
Kontakte** (internal contacts) are created with it, and both can be renamed. When collapsed, the table shows the first name and the
number of others; when expanded, all of them with their address. The update to 1.5.0 merges the text fields “Ansprechpartner” and “E-Mail” for
this, and the old values are kept as removed attributes “… (Text)”.

In addition, every business partner has a fixed **ID** such as `leaper-001`. The app assigns it consecutively on creation. It cannot be
changed and is not assigned again even after deletion. Entries from older versions have their ID immediately after the update.

A click on a row opens a window with all fields of the business partner, which can also be edited there. With the keyboard, the ID
opens it. “Edit” at the end of a row still edits directly in the table.

In the table every entry is on one line, longer values are cut off and several OPIDs are shown as a number. The arrow in front of the
ID expands the entry. While editing, Shift+Enter makes a new line and Enter saves. The table loads more rows while
scrolling; search and sorting always apply to all entries.

- **Renaming and sorting** do not change any values.
- **Removing** hides the attribute. The values stay stored, and “Restore” brings both back.
- **Changing the type or the selection values** only works if all existing values fit. Otherwise nothing changes, and the message names examples.
- **New mandatory field:** Existing partners stay valid until they are edited the next time.

- **Can be filled in “only if … = Yes”:** The attribute can only be filled in if the chosen yes/no attribute is set to “Yes”, for example
  critical infrastructure sectors only for a certain domain. If “Yes” is withdrawn, the app warns before it removes the values. Values from the
  time before the rule stay and are marked with ⚠ in the table.

## Group structure

In the column “Group”, business partners can be linked as parent and subsidiary, each with a share in per cent. All
signed-in users may do this.

- A subsidiary can have several parents, together at most 100 %. An empty share means “unknown”.
- Several levels are possible. For second-tier subsidiaries and further levels, the view shows the calculated share per path (60 % of 50 % = 30 %).
- Circles (A holds B, B holds A) are not allowed.
- The Excel export contains the links in the sheet “Beteiligungen” (shareholdings).

## Graph

The graph shows the relationships as a hierarchy, each level on a translucent layer: industries, critical infrastructure sectors, parents and independent
companies, subsidiaries, second-tier subsidiaries and further levels, OPIDs. Group links are dashed and carry the share.
Companies with the same OPID label are attached to the same node. A click highlights the connections of a node. From 26
group links onwards, the shares are only shown at the node you clicked.

The first two attributes of type yes/no, initially “Industrie A” and “Industrie B”, are equal and divide the graph into two
pillars. Companies are below their pillar. If one belongs to both, it is in the middle where the pillars overlap.
Companies without an industry are to the right.

Every attribute of type selection, multiple selection or links gets its own layer that can be shown and hidden, for example
“KRITIS-Sektoren”. It is created with the critical infrastructure sectors from [section 4 of the German KRITIS umbrella act](https://www.gesetze-im-internet.de/kritisdachg/__4.html).
The admin defines names and selection values under “Manage attributes”, and they then also apply in the graph.

**Update to 1.4.0:** Industrie A and B used to be multiple selections with sectors. Partners with an entry there are set to
“Yes” afterwards. The sectors are kept as the removed attribute “Industrie A (Branchen)” and can be restored.

Above the graph you can filter by one or more OPIDs, also by clicking an OPID and “Filter by this”. Only the
companies with one of these OPIDs and their connections then remain. “Contacts as Excel” delivers all contact persons and internal
contacts for them with company, name and e-mail. The column “Kontaktart” distinguishes the two. Companies without a contact are
included in the list and marked. The filter works for every attribute of type links.

## Leaper

While someone is maintaining something (partner, group, document, note, attributes, release notes), a little leaper hops after the mouse. It
does not intercept clicks and stays away if “reduced motion” is set in the operating system or the device has no mouse.

## Release notes

The info icon next to the version number opens the release notes. Admins create entries there, each with version, date and text, and
change or delete them. Everyone else only reads them. Every version brings its own entry: `app/release_notes/<version>.txt`,
with the date in the first line, followed by the text. The app enters it exactly once at startup. Changes and deletions by admins are
kept, and a custom entry with the same title takes precedence. The English version of a delivered entry is in
`app/release_notes/en/<version>.txt` (text only). It is shown in the English interface as long as nobody has changed the entry; custom and changed
entries appear as they were written. The state of the image (`sha-…`) is at the bottom of the window.

## Export

“Export Excel” and “Export YAML” always deliver all business partners, regardless of the search. Both contain ID, tier, all
attributes, the shareholdings, the documents with type, link or path and expiry date, and the notes with author and date. In Excel,
shareholdings, documents and notes are on separate sheets; in YAML, documents and notes are with the partner.

## Tiers

Every business partner automatically gets a tier. It follows from its documents and cannot be changed by hand:

| Tier | Condition |
|---|---|
| Platinum | at least one valid cooperation agreement |
| Gold | at least three valid NDAs |
| Silver | one or two valid NDAs |
| Stone | everything else |

Expired documents do not count; those without an expiry date are considered valid. If a contract expires, the tier changes by itself.
The rule is in `app/tiers.py` (export) and `app/static/js/tiers.js` (interface), the colours are in `theme.css`.

## Notes

A click in the column “Notes” opens a window with the slips of the business partner. The app sets date and author from the
sign-in at the portal. The window has its own search by text, author and date, across all business partners if desired. The search
above the table also finds partners by their notes. All signed-in users may read and write, but only the person who
wrote the note and admins may change and delete it.

**Update to 1.6.0:** Text attributes with “Notiz” in their name become the first slip of each partner, without author and date. The attribute itself
is kept as a removed attribute and can be restored.

## Radar

The tab “Radar” shows which partner has skills in which topic. Topics are the sectors, tiers are the rings, with platinum on the inside.
The app splits notes and all text attributes with “Beschreibung” in their name into sentences and assigns every sentence to a topic. Clicking
a dot shows the sentences behind it; other sentences about the same partner are folded below. Filled means: backed by a note; empty: only in the description; dashed: a sentence
mentions a reservation such as “no real know-how”.

- **Topics** are managed by admins directly in the tab, three to twelve, each with a list of keywords. Eight are provided as a suggestion.
  Abbreviations and technical terms that are common in your organisation belong in the keywords.
- **Correcting** is open to all signed-in users, and it applies to everyone. A correction is attached to the exact sentence and disappears when it is
  changed or deleted. Only a checksum of the sentence is stored, neither the text nor who made the correction.
- **Notes** always count only for the partner they belong to, and only if they say something about its skills. They therefore have to match a
  topic more clearly than descriptions. A note that is left out can be assigned by hand, as long as the partner has at least one dot.
- **Negative notes** put a small red exclamation mark at the top right of the dot. If the criticism belongs to a topic, it marks that dot only,
  otherwise all dots of the partner. The app recognises it by a list of words, so it misses irony and paraphrases; “Negative” at the sentence
  corrects it for everyone.
- **Arrangements** such as appointments, invoices and phone calls are left out. Names of the people at the partner do not count.
- **Accuracy:** Of 32 invented sentences that were not known during development, 23 were assigned to the right topic; of 12 arrangements,
  11 were left out. Of 15 further critical notes the word list recognised 9, and it marked 1 of 15 harmless ones by mistake; the words missing
  there have since been added in part. Uncertain assignments are marked. The app recognises reservations only by a short list of words.

The evaluation runs in the app, without a language model and without access to the outside. It compares words with the keywords using
word vectors that are included as a file (`app/vectors`, around 5 MB). They come from the “Explosion fastText Vectors” (CC0) of the
spaCy package `de_core_news_lg` and were reduced in size with [`tools/vectors.py`](tools/vectors.py).

### History

The slider above the radar shows the state on an earlier day, and “Play” runs from the beginning to today. On request the radar marks
changes within 30 days, 90 days, one year or since the beginning. Every change is listed with its date below and at the partner.

| Information | Counts from | Note |
|---|---|---|
| Note | its date | Deleted notes also disappear from the history. In a changed note, new sentences count from the change |
| Description | the entry, since 1.11.0 | Sentences from the time before are there from the beginning; their start is not known |
| Tier | entry of the document until expiry | Since 1.11.0 the period of a deleted document is kept |

The history is always calculated with today's topics, keywords and corrections, also retroactively. They therefore change the whole picture and
do not look like a development of the partner. Only for sentences that someone has taken out of the description does the former topic remain.

For this, the app stores for each partner: checksum and start of a sentence (`radar_since`), topic and period of sentences removed from the
description (`radar_past`), type and period of deleted documents (`documents_past`). They contain no texts, links or names. Everything is deleted together with the
business partner.

## Reviewing personal data

The tab “Review” shows contact persons, internal contacts and all other entries of type “People” whose details
nobody has confirmed for a while. The counter on the tab and a hint in the table are reminders; the app does not send messages.

- **Period:** initially 12 months, changed by admins directly in the tab. It counts from the last review.
- **“Still current”** resets date and user. All signed-in users may do this. Anyone who enters a person or changes their
  details has thereby reviewed them as well.
- **“Delete”** removes the person for good, also from the removed attributes of the same business partner. Texts there that contain the person's
  full name or e-mail address are dropped entirely. Only the user `admin` may do this. The app never deletes anything on its own.
- **Not covered** are notes, the same person at other business partners, earlier exports, backups and traces.
- **Entries from before 1.9.0** count from the last change to their business partner.

When editing a row, every signed-in user can still replace or remove people.

## Documents

For every business partner, NDAs, cooperation agreements and other documents can be stored with a “Valid until” date, each as a link
(`https://…`) or as a path (`\\server\folder\file.pdf`, `P:\…`). A browser does not open paths from a web page, so there is a
“Copy path” instead. The target controls who may open a document. Empty means unlimited. From 90 days before expiry onwards, documents are marked in the table and the list of documents, and the counter on the tab
shows how many there are. The app does not send notifications.

All signed-in users can view, add and delete documents. Files uploaded up to version 1.3.0 can still be
retrieved and are stored unencrypted in the data folder.

## Deleting and simultaneous editing

Only the user `admin` deletes business partners. This is final and also removes their links and notes. If documents are stored, they must be
deleted first. If two people edit the same entry, the second one is warned instead of overwriting the
change made by the first.

## Starting locally

First start app-portal (port 8097), then:

```bash
docker login dhi.io      # once, with a free Docker account
cp .env.example .env
docker compose up -d --build
```

Sign in at http://localhost:8097 and then open http://localhost:8766. If the portal runs directly on the computer instead of as a
container, it must be reachable for Docker: `PORTAL_HOST=0.0.0.0`.

The container does not run as root. On Linux without Docker Desktop, therefore set `APP_USER` in `.env` to the owner of the folder `data`
and create the folder first (`mkdir -p data`). If an earlier version created it as root, run
`sudo chown -R "$(id -u):$(id -g)" data` once.

Without Docker:

```bash
pip install -r requirements-dev.txt
cd app && DATA_DIR=../data PORTAL_PUBLIC_URL=http://localhost:8097 uvicorn main:app --port 8766 --reload
```

Tests: `python -m pytest -q`

## Tracing with Langfuse

Every change and every export creates a trace: `create-partner`, `update-partner`, `delete-partner`, `update-attributes`,
`save-share`, `delete-share`, `add-document`, `update-document`, `open-document`, `delete-document`, `create-note`, `update-note`, `delete-note`, `confirm-contact`, `delete-contact`, `update-review`, `update-radar-topics`, `correct-radar`, `undo-radar-correction`, `export-excel`, `export-yaml`, `export-contacts`, each with user, role, duration and error status. Merely viewing the table is not recorded.

To switch it on, set `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL` (self-hosted Langfuse version 3 or later).
Without keys, tracing is off.

File contents never go to Langfuse. The values of the business partners are **not** transferred either, because they may be contact data. With `LANGFUSE_LOG_CONTENT=true`
they are included. This differs from quackflow-F14, where the transfer is the default.

## Hardened image

As with [bloodhound-F14](https://github.com/LilianDK/bloodhound-F14), the image builds on the
[Docker Hardened Images](https://docs.docker.com/dhi/) (`dhi.io/python:3.12-debian13`):

- **No shell, no Debian package manager.** pip is included in the base image, but as a user without root rights it cannot change anything in the app. `kubectl exec … sh` therefore does not work; use `kubectl debug` for troubleshooting.
- **Not root:** The image runs as user 65532. In the cluster, 10001 from the chart still applies, and the data in the
  data storage belongs to this user.
- **Checked before the upload:** The workflow runs the tests inside the finished image, with a read-only file system and without
  special rights.

Building requires a sign-in at `dhi.io`. The workflow uses the same token for this as for Docker Hub.

## SBOM

The SBOM (software bill of materials) lists all packages in the image with version and licence: Python packages and Debian packages. The
workflow “Docker Hub” creates it anew with every build:

- **As a file** (CycloneDX, JSON): open the run in GitHub under Actions; `leaper-arc-sbom.cdx.json` is at the bottom under Artifacts.
  GitHub deletes it after some time, normally after 90 days.
- **On the image** (SPDX), as long as the image exists:

```powershell
docker buildx imagetools inspect schiggyldk/leaper-arc:latest --format '{{ json (index .SBOM "linux/amd64").SPDX }}'
```

The interface uses no third-party libraries.

## Kubernetes with Helm and Argo CD

Structured like quackflow-F14: push to `main` → tests → image on Docker Hub → tag in
[`values-prod.yaml`](charts/leaper-arc/values-prod.yaml) → Argo CD syncs.

1. In GitHub, create `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` under *Settings > Secrets and variables > Actions* (permission “Read & Write”).
2. Create the application in Argo CD, for the values see [`argocd/application.yaml`](argocd/application.yaml).
3. Point the HTTPRoute of the platform to the service `leaper-arc` (namespace `leaper-arc`, port 80).
4. In app-portal, add a tile under `apps:` in `charts/app-portal/values-prod.yaml`:

```yaml
  - name: leaper
    area: ARC
    uses: ["03"]
    description: Geschäftspartner pflegen
    url: https://apps.example.com/leaper/
    category: Wissen
    color: "#12a594"
    tags: [ARC, geschäftspartner]
```

`portal.url` must point to the service of app-portal. Langfuse keys go into a secret, never into the repository:

```powershell
kubectl -n leaper-arc create secret generic leaper-arc-secrets --from-literal=LANGFUSE_PUBLIC_KEY=... --from-literal=LANGFUSE_SECRET_KEY=...
```

The data is on a PVC, so exactly one pod runs. The PVC is kept when the app is deleted. The chart does not set up a backup
of the PVC.

## Structure of the code

| Location | Content |
| --- | --- |
| `app/main.py` | start of the app, errors, status; overview of all modules at the top of the file |
| `app/routes/` | endpoints of the API, one module per area |
| `app/storage/` | SQLite, one module per area; `migrations.py` converts older data |
| `app/static/js/` | interface without a framework and without a build; the entry point is `main.js` |
| `app/static/js/lang.js`, `lang-en.js` | language button and English texts |
| `app/static/css/` | look, one file per area; all values come from `theme.css` |
| `app/topics.py`, `app/vectors/` | assignment of the sentences to the topics of the radar, with word vectors |
| `tests/` | tests for the API and the English texts |

## Adjusting the look

Font, spacing, corners and colours are in [`app/static/css/theme.css`](app/static/css/theme.css), the background pattern in
`app/static/img/pattern-light.svg` and `pattern-dark.svg`.

## Licence

MIT, see [LICENSE](LICENSE).
