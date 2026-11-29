🖨️ SanPrint

SanQR code 

both are same for the one shop to be free

Skip the WhatsApp queue. Scan, upload, pay, print.

SanPrint is a free, self-hosted web app that digitalises print-shop orders. Customers scan a QR code in the shop, upload their files, choose print options and pay by UPI. The shopkeeper gets a clean live queue on the shop PC and prints in one click.

🚧 Status: In active development. Part of the SanStudio project family.

❓ The problem

At a traditional print shop, customers send documents over WhatsApp or email, then explain copies, colour or black-and-white, and front-and-back printing, and pay manually. When the shop is busy, orders get buried in chats and mistakes happen.

✅ The solution

SanPrint replaces that back-and-forth with a clear order flow:

Customer scans the shop's QR code.
Uploads files and picks options.
Sees the exact price instantly.
Pays through GPay, PhonePe or any UPI app, or chooses cash.
The shopkeeper sees the order in a live queue and prints.
✨ Features
Customer page (mobile-first)
Upload multiple files: PDF, images, Word documents
Per-file options: copies, colour or black and white, single or double-sided, paper size, notes
Live price breakdown, calculated from the shop's own rates
One-tap UPI payment, or pay cash at the counter
Order confirmation with a token number and live status updates
Shopkeeper dashboard (desktop-first)
Password-protected login
Live order queue with new-order alerts, first in first out
Full order details, file preview and download, print button
Status flow: Received → Payment confirmed → Printing → Ready → Completed
Pricing and shop settings, open or closed toggle
Searchable order history, daily revenue and pages-printed reports
Customer list with order counts
🧱 Tech stack
Layer	Choice
Server	Python + Flask
Database	SQLite
File storage	Local uploads folder
Front end	HTML, CSS, vanilla JavaScript
Hosting	The shop's own PC, 100% free

No paid services, no database server, no build step.

🚀 Getting started
bash
# 1. Clone the repository
git clone https://github.com/A-Santhosh-Hub/SanPrint.git
cd SanPrint

# 2. Install requirements
pip install -r requirements.txt

# 3. Run the server
python app.py

On Windows, shopkeepers can simply double-click start.bat.

Then open http://localhost:5000 on the shop PC. On first run you will be asked to set the dashboard password.

⚙️ Configuration

Shop name, UPI ID, pricing, file retention and the public address are all set from the dashboard or the config file. See the config file for the available options.

🔗 Permanent QR code

The shop PC gets a new public link each time it starts, but a printed QR code must never change. The companion project, SanPrint-QR, solves this with a small free redirect page that always points to the current link.

🗺️ Roadmap
[x] Local server, customer page and shopkeeper dashboard
[ ] Automatic free tunnel on start
[ ] Permanent QR redirect (SanPrint-QR)
[ ] Automatic UPI payment confirmation
[ ] Multi-shop support
🔒 Privacy and safety
Prices are always calculated on the server
Uploaded files get random IDs and are auto-deleted after a set number of days
Dashboard and file downloads require login
📄 License

MIT License. See LICENSE for details.

Built by Santhosh A · SanStudio
