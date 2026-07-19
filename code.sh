cd ~/cloud-bot

# Create .gitignore first (use the content above)
nano .gitignore
# Paste the content, save (Ctrl+X, Y, Enter)

# Initialize git
git init

# Add all files EXCEPT those in .gitignore
git add .

# Check what's being tracked (database should NOT appear)
git status

# First commit
git commit -m "Initial commit - Telegram Cloud Storage Bot"

# Connect to your repo (create one on GitHub first)
git remote add origin https://github.com/YOUR_USERNAME/cloud-bot.git
git branch -M main
git push -u origin main
