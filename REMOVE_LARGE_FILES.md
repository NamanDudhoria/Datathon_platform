# Remove Large Files from Git History

**Your repo:** `NamanDudhoria/Datathon_platform`

## Problem
Large files are in git history, so GitHub rejects the push:
- `dataset/transactions_datathon_ready.csv` (214.79 MB - exceeds 100 MB limit)
- `datathon_data/transactions_data.csv` (89.41 MB)
- `core/static/core/pdfs/Hands-On_Machine_Learning_with_Scikit-Learn-Keras-and-TensorFlow-2nd-Edition-Aurelien-Geron.pdf` (55.83 MB)

## Solution: Use BFG Repo-Cleaner (Easiest)

1. **Download BFG Repo-Cleaner:**
   - Go to https://rtyley.github.io/bfg-repo-cleaner/
   - Download `bfg.jar`

2. **Clone a fresh copy of your repo:**
   ```powershell
   cd D:\
   git clone --mirror https://github.com/NamanDudhoria/Datathon_platform.git Datathon_platform.git
   ```

3. **Run BFG to remove large files:**
   ```powershell
   java -jar bfg.jar --delete-files transactions_datathon_ready.csv Datathon_platform.git
   java -jar bfg.jar --delete-files transactions_data.csv Datathon_platform.git
   java -jar bfg.jar --delete-files Hands-On_Machine_Learning_with_Scikit-Learn-Keras-and-TensorFlow-2nd-Edition-Aurelien-Geron.pdf Datathon_platform.git
   ```

4. **Clean up and push:**
   ```powershell
   cd Datathon_platform.git
   git reflog expire --expire=now --all
   git gc --prune=now --aggressive
   git push --force
   ```

5. **Update your local repo:**
   ```powershell
   cd D:\Datathon_website
   git fetch origin
   git reset --hard origin/main
   ```

## Alternative: Manual Reset (if BFG doesn't work)

**⚠️ Warning: This will rewrite history. Make sure you have a backup!**

1. **Backup your current work:**
   ```powershell
   cd D:\Datathon_website
   git stash
   ```

2. **Find the commit before large files were added:**
   ```powershell
   git log --oneline --all
   ```
   Note the commit hash BEFORE the large files were added (probably before "first commit").

3. **Reset to that commit (replace COMMIT_HASH):**
   ```powershell
   git reset --hard COMMIT_HASH
   ```

4. **Re-add all files except large ones:**
   ```powershell
   git add .
   git commit -m "Clean commit without large files"
   ```

5. **Force push (⚠️ This rewrites remote history):**
   ```powershell
   git push origin main --force
   ```

## After cleanup

The large files will remain on your local machine and EC2 (they're in `.gitignore` now), but won't be in git history, so you can push successfully.
