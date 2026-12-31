# Snapshot rollback

Use this when a published snapshot is wrong and the previous data should go live again.

1. Pause the daily ingestion workflow so the next run does not publish the same data again.
   - Open the repository on GitHub.
   - Go to **Actions** → **Ingest mutual fund snapshots**.
   - Open the **···** menu and choose **Disable workflow**.
2. Revert the snapshot commit on the default branch. Ingestion commits only `data/processed/` and `data/snapshots/`, so the revert restores `schemes.json`, the snapshot folders, and `CURRENT` together.

   ```bash
   git checkout main
   git pull
   git revert <snapshot-commit>
   git push
   ```

3. Confirm that the restored snapshot is active. After the revert is deployed, `/api/v1/health` should show the previous snapshot ID.
4. Leave the workflow disabled until the source data or parser is fixed, then enable **Ingest mutual fund snapshots** again.
