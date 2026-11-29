# Public repository, discovery and download feeds

This repository holds the code, tests and build tools. The public
[`saawant12/orbit-play-ps5`](https://github.com/saawant12/orbit-play-ps5)
repository is what users see: a user-first README with the logo and screenshots,
user guides, an `llms.txt` index, a JSON catalogue, the Payload Manager feed,
issues and releases. It contains no source code; each release attaches the
matching `orbit-play-<version>-source.tar.gz` built here. The tools expect a
checkout of it next to this one, at `../orbit-play`.

## What each public file does

| File in the public repository | Purpose |
| --- | --- |
| `README.md` | User benefits, tested setup, beta status, setup steps, screenshots and troubleshooting |
| `guides/account-setup.md` | User version of [preparation and recovery](../ps5/docs/preparation.md); keep the two in step |
| `guides/play-away-from-home.md` | User version of play away from home ([Orbit Link](../link/README.md)) |
| `release-notes/` | One file per release, the text of its GitHub release |
| `llms.txt` | Concise context and links for agents reading the repository |
| `catalogue.json` | Product version, component licences, tested setup and published releases |
| `payloads.json` | Payload Manager's custom source feed |
| `.github/repository.json` | Desired GitHub About description, topics, homepage and preview image |
| `.github/ISSUE_TEMPLATE/` | Bug report form, including the diagnostics export |
| `assets/` | Share card, scaled brand images and app screenshots |

Tested firmware and hardware results belong in the public README, not in the app.

These files make the project easier to understand and discover; they do not
guarantee search ranking or inclusion in an AI system. `llms.txt` is a
[proposed documentation convention](https://llmstxt.org/), not an access policy.

GitHub controls the repository page's HTML and social meta tags. A `<meta>` tag
in a README cannot configure those. Set GitHub's About description and topics,
and upload the repository social preview. The website at orbitplay.dev, set as
the repository's homepage, is built from this repository's guides.

## Configure the GitHub repository

The public repository is `saawant12/orbit-play-ps5`. Its metadata file is a
settings recipe; GitHub does not apply it automatically.

Preview the exact settings command:

```sh
python3 tools/repository-metadata.py --repo saawant12/orbit-play-ps5
```

Apply it to that repository:

```sh
python3 tools/repository-metadata.py --repo saawant12/orbit-play-ps5 --apply
```

This sets the description and adds the documented topics. It does not create a
repository, push code, upload a release or remove existing topics. A null homepage
means leave that setting unchanged. Use a homepage only when there is a real site.

In GitHub **Settings → General → Social preview**, upload
`../orbit-play/assets/social-preview.png`. GitHub's recommended
size is 1280 × 640 and the file must be below 1 MB; see the
[official social-preview guide](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/customizing-your-repositorys-social-media-preview).

The catalogue, README and `llms.txt` identify the public repository and link to
its issues and releases. After the documentation is pushed, use raw-file URLs
from the public repository for the Payload Manager feed. Do not advertise a
download before a release exists.

## Publish a matching download feed

Until the first release is published, the catalogue has `publicReleaseAvailable: false`
and no `releases`, and `payloads.json` has an empty array: a local build is not a
published download.

While testing a new version, retain the existing published release in the
catalogue and feed. Their version advances only after that release is public.
Use `v<version>` as the tag and `Orbit Play <version> (Beta)` as the title;
the word Beta is not part of the version or tag. GitHub's Pre-release flag stays off.

After the [beta gates](BETA.md) are satisfied:

1. Build both components with `make release` here, review their status, and
   publish all the matching release assets together in the public repository's
   Releases, as described in [releasing](RELEASING.md).
2. Download the uploaded assets and verify `SHA256SUMS`. Confirm each direct
   asset URL works without authentication. Do not publish a draft/private URL.
3. Add a release entry to the public `catalogue.json`. Each entry has `version`, the release
   page `url`, `hardwareVerified`, and `artifacts`. Copy each artifact's `file`,
   `bytes` and `sha256` from the verified `release.json`, adding its direct HTTPS
   download `url`. Put the newest advertised release first and set
   `publicReleaseAvailable` to true. Retain the actual validation status.
4. Populate the public `payloads.json` from that release's ELF, using `name`, `filename`,
   `url`, `description`, `version`, `category` and `checksum`. Use `v` plus the
   release version, category `Utilities`, and the artifact's SHA-256 as `checksum`.
   Keep the top-level `name` **before** `payloads`: the upstream parser requires
   this order. The filename and URL must name the exact versioned release ELF.
5. In the public repository, link the README and `llms.txt` to the release and
   the raw payload feed, and document any remaining beta limitations. Run
   `make check-docs` here, then push the public repository.

The [Payload Manager format](https://github.com/itsPLK/ps5-payload-manager/blob/main/CUSTOM_REPOSITORIES.md)
defines the feed. It accepts an array of payloads with direct download URLs;
the checksum is the full 64-character SHA-256 of the ELF. The feed must never
point to a placeholder, a local build path or a different component's checksum.

## Keep discovery data accurate

Update the catalogue's current `version` whenever `VERSION` changes. Component
licences and test targets must match the guides; preserve the distinction between
a target and confirmed support. The releases list can continue to advertise an
older published version while a newer version is in development.

`make check-docs` checks local Markdown destinations in both repositories,
product-version consistency, repository metadata, preview dimensions, and
feed/catalogue artifact agreement. It skips the public checks with a notice when
`../orbit-play` is absent; pass `PUBLIC=/path/to/orbit-play` to use another folder.
It is also run by `make test` and therefore `make release`. It does not access
the network or prove that a release asset is live; step 2 above remains required.

To edit the social card, change `assets/social-preview.svg` here, then render it
into `../orbit-play/assets/` with the existing Mac build environment:

```sh
QT_QPA_PLATFORM=offscreen app/.venv/bin/python tools/render-social-preview.py
```

The social card uses Orbit Play's shared pixel O and wordmark, and stays
platform-neutral. The public brand images are scaled copies of
[`assets/brand`](../assets/brand/README.md). Application screenshots use sample
data and must keep their caption saying so.
