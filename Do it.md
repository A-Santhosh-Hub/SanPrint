SanPrint - Stage 1 Build Prompt
Paste everything below into the VS Code AI tool.
Role
You are a senior full-stack engineer. Build SanPrint, a web app that digitalises print-shop orders. Work autonomously and deliver a complete, runnable project with minimal questions. If something is ambiguous, choose the simplest sensible option and note it in the README.
The problem
At traditional print shops, customers send documents over WhatsApp or email, then tell the shopkeeper the copies, colour or black-and-white, and pay manually. When the shop is busy, orders get lost in chats. SanPrint replaces that with a clean online order flow and a live queue for the shopkeeper.
Hard constraints
• Everything must be 100% free. No paid services, no paid APIs.
• It runs locally on the shop's Windows PC. That PC is the server.
• Backend: Python with Flask. Keep it low-load and simple.
• Storage: SQLite for data plus a local uploads folder for files. No MongoDB or other database servers.
• Front end: plain HTML, CSS and vanilla JavaScript. No frameworks, no build step, no CDN dependencies that break offline.
• The shopkeeper starts everything by double-clicking a start file (start.bat). It installs requirements if needed and launches the server.
• Later stages (do NOT build now, but keep the code ready for them): a Cloudflare tunnel started automatically, and a Firebase-backed permanent QR redirect. Keep the server address configurable and read it from a config file.
Customer experience (mobile-first web page)
The customer scans a QR code in the shop and lands on the customer page. Flow:
1.  Enter details: name and mobile number.
2.  Upload files: PDF, images (JPG, PNG), and Word documents. Allow multiple files. Show file name, size, and a page count for PDFs. Show upload progress. Enforce a sensible size limit and show friendly errors.
3.  Choose print options for each file: number of copies, colour or black and white, single-sided or double-sided (front and back), paper size (A4 default, A3, A5), and an optional note.
4.  Live price summary: the price updates instantly as options change, calculated per page from the shop's rates, with a clear breakdown and a total.
5.  Pay: a pay-by-UPI button that opens GPay, PhonePe or any UPI app using a upi:// deep link built from the shop's UPI ID, the exact amount, and the order number. Also a Pay with cash at the counter option.
6.  Order confirmation page: shows the order number, a token number, status, and total. The page auto-refreshes the status (Received, Payment confirmed, Printing, Ready for pickup, Completed, Cancelled) so the customer can watch it without asking.
Design: clean, modern, trustworthy. Large touch targets, clear typography, soft shadows, rounded cards, one calm accent colour, light theme with a tasteful dark mode. Friendly empty states and error messages. It must feel professional enough that a stranger is comfortable paying through it.
Shopkeeper dashboard (desktop-first, on the shop PC)
Protected by a login (password set on first run, stored hashed). Sections:
1.  Live order queue: new orders appear automatically without refreshing (use polling every few seconds, with a sound or visual alert for new orders). Each card shows token number, customer name and mobile, files, copies, options, total, payment method, payment status, and time received. Orders are ordered by arrival, first in first out.
2.  Order detail view: every detail of the order, with buttons to preview or download each file, open for printing, and print directly (use the browser print flow for the file, or open it with the default Windows app). Status buttons: Confirm payment (UPI or cash received), Start printing, Mark ready, Mark completed, Cancel with a reason.
3.  Pricing settings: per-page rates for black and white, colour, double-sided discount or rate, paper sizes (A4, A3, A5), and an optional minimum order charge. Changes apply instantly to new orders.
4.  Shop settings: shop name, shop UPI ID, shop phone, opening status toggle (Open or Closed; when closed, the customer page shows a friendly closed message), and file retention (auto-delete uploaded files after a chosen number of days).
5.  History and reports: searchable, filterable order history (by date, status, customer, payment method). Daily summary with total orders, pages printed, revenue, cash versus UPI split, and a simple chart of the last 7 days.
6.  Customer list: names and numbers with their order counts, so regular customers are easy to find.
Design: clean, spacious, readable at a glance from a distance. Clear status colours. Keyboard friendly. Same visual identity as the customer page.
Data accuracy and safety
• Prices are calculated on the server, never trusted from the browser. Recalculate on submit.
• Validate file types, sizes and counts. Sanitise file names. Store files under random IDs.
• Use database transactions so an order is never half-saved.
• Generate unique order numbers and short daily token numbers that reset every day.
• Protect the dashboard routes and file downloads with the login. Customers can only see their own order by its unguessable ID.
• Add basic rate limiting on uploads and order creation.
• Log errors to a file.
Project structure
Create a tidy structure: app entry point, routes split into customer and admin, a database module, pricing module, templates and static folders, uploads folder, config file, requirements.txt, start.bat, and a README. Comment the code clearly and keep functions small.
Deliverables and checks
1.  The full working project.
2.  A README with setup, how to start, how to change settings, and how later stages will plug in.
3.  Seed the database with sensible default prices and a demo shop name.
4.  Test the whole flow yourself: upload a PDF and an image, place a UPI order and a cash order, confirm payment in the dashboard, move it through every status, and verify the price maths.
5.  At the end, report what you built, how to run it, and any assumptions you made.
If you hit an error, fix it yourself and show me the exact error output only if you cannot resolve it.