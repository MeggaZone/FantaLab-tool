import subprocess
import os

os.chdir(r"c:\Users\Michele Aguzzi\Documents\New project")

# Inizializza repository
subprocess.run(["git", "init"], check=True)
print("✓ Repository initialized")

# Configura git user
subprocess.run(["git", "config", "user.email", "michele@example.com"], check=True)
subprocess.run(["git", "config", "user.name", "Michele Aguzzi"], check=True)
print("✓ Git user configured")

# Aggiungi remote
subprocess.run(["git", "remote", "add", "origin", "https://github.com/MeggaZone/FantaLab-tool.git"], check=True)
print("✓ Remote origin added")

# Aggiungi tutti i file
subprocess.run(["git", "add", "."], check=True)
print("✓ Files staged")

# Crea commit
subprocess.run(["git", "commit", "-m", "Initial commit: Fantacalcio Draft Assistant"], check=True)
print("✓ Commit created")

# Push
subprocess.run(["git", "push", "-u", "origin", "main"], check=True)
print("✓ Pushed to GitHub")
