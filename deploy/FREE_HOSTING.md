# Host Kite for free (Oracle Cloud Always Free)

Cost: ₹0. Oracle's Always Free tier gives you a server in Mumbai or Hyderabad that stays free permanently, with a disk that keeps your students' accounts. A card is needed once to verify you; Always Free resources are not charged.

Time: about 45 minutes the first time.

## 1. Create the Oracle Cloud account
1. Sign up at **cloud.oracle.com** → "Start for free".
2. **Home region:** pick **India West (Mumbai)** or **India South (Hyderabad)**. You can't change it later.
3. Finish the card verification. Stay on the free tier (don't upgrade to "Pay As You Go" unless you choose to).

## 2. Create the server
1. Menu → **Compute → Instances → Create instance**.
2. **Image:** Canonical **Ubuntu 24.04**.
3. **Shape:** "Change shape" → **Ampere** → `VM.Standard.A1.Flex`, **1 OCPU, 6 GB memory** (look for the "Always Free-eligible" label). If Ampere says "out of capacity", try again later or use `VM.Standard.E2.1.Micro` (also free; slower but fine to start).
4. **SSH keys:** "Generate a key pair for me" → **download both keys** and keep them safe.
5. Create. Note the **Public IP address** shown on the instance page.

## 3. Open the web ports
Instance page → click the **Subnet** → **Default Security List** → **Add Ingress Rules**:
- Source CIDR `0.0.0.0/0`, TCP, destination port **80**
- Source CIDR `0.0.0.0/0`, TCP, destination port **443**

## 4. Get a free web address
1. Go to **duckdns.org**, sign in, create a subdomain such as `kite-yourname`.
2. Put your server's **Public IP** in the "current ip" box → update.
   Your address is now `kite-yourname.duckdns.org`. (Later you can buy a `.in` domain for ~₹500/year and point it at the same IP.)

## 5. Put Kite on the server
From your Mac's Terminal (replace the key path and IP):
```bash
chmod 600 ~/Downloads/ssh-key-*.key
ssh -i ~/Downloads/ssh-key-*.key ubuntu@YOUR_PUBLIC_IP
```
On the server, get the code. Easiest is a **private GitHub repo** (push this project to it first), then:
```bash
git clone https://github.com/YOUR_USERNAME/kite.git kite
cd kite
bash deploy/setup.sh kite-yourname.duckdns.org
```
The script installs Docker, opens the server firewall, generates the secrets, starts Kite with HTTPS and schedules a daily backup. After a minute, open **https://kite-yourname.duckdns.org**.

## 6. Password-reset emails (free)
1. Sign up at **brevo.com** (free: 300 emails/day) → **SMTP & API** → create an SMTP key.
2. On the server: `nano ~/kite/deploy/.env` and fill in
   ```
   KITE_SMTP_HOST=smtp-relay.brevo.com
   KITE_SMTP_PORT=587
   KITE_SMTP_USER=your Brevo SMTP login
   KITE_SMTP_PASSWORD=your Brevo SMTP key
   KITE_MAIL_FROM=Kite <the email you verified in Brevo>
   ```
3. Run `bash deploy/setup.sh` again.

Optional: add `GEMINI_API_KEY=...` the same way (use a **new** key, not the one shared earlier).

## 7. Know when it's down (free)
Create a free monitor at **uptimerobot.com** for `https://kite-yourname.duckdns.org/api/health`.

## Everyday commands (on the server, in `~/kite`)
| What | Command |
|---|---|
| Ship new code (after `git push` from your Mac) | `bash deploy/update.sh` |
| See logs | `sudo docker compose -f deploy/docker-compose.yml logs -f kite` |
| Back up now | `sudo docker compose -f deploy/docker-compose.yml exec kite python scripts/backup.py` |
| Admin token | `grep KITE_ADMIN_TOKEN deploy/.env` |

Backups are in `~/kite/deploy/data/backups` (14 days kept). Once a month, copy one to your Mac:
`scp -i KEY ubuntu@IP:"kite/deploy/data/backups/kite-$(date +%Y%m)*.gz" .` (or set up rclone to Google Drive).

## Limits of the free setup
- One server: fine for thousands of students. If it gets busy, Oracle's free tier allows up to 4 OCPUs / 24 GB on the same machine.
- If Oracle ever reclaims an idle free server, you restore from a backup on a new one: run `setup.sh`, then put the backup into `deploy/data/kite.db`.
