# CLAUDE.md — ha-airmaster

Home Assistant custom integration for AirMaster air-handler units. The README covers what it does, how it installs and how to run the tests.

## Releasing a version

Home Assistant installs this repo through the Marketplace, which offers a GitHub release as an update and shows its tag and notes.

1. A PR that changes behaviour raises `version` in `custom_components/airmaster/manifest.json`.
2. After the PR merges, publish a release from `main` whose tag is `v` plus that version:

   ```bash
   git checkout main && git pull --ff-only
   gh release create v0.2.3 --target main --title "0.2.3" --notes-file notes.md
   ```

3. Write the notes for someone running the integration: what changed for them, and anything to do after the update.

A merge that leaves `manifest.json`'s version alone gets no release.
