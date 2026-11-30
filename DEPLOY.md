# First deploy (about 15 minutes)

You need: a GitHub account, a Vercel account (free Hobby plan, sign up with GitHub).

1. Create an empty private GitHub repo called `payment-matcher` (no README).
2. On your Mac, in Terminal:

       cd ~/Desktop/M1_Backup/"Rentesy project"/app
       git init
       git add .
       git commit -m "Hello-world Next.js app with a Python function"
       git branch -M main
       git remote add origin https://github.com/amanetize/payment-matcher.git
       git push -u origin main

3. Go to https://vercel.com/new, pick "Import Git Repository", choose `payment-matcher`.
4. Leave every setting as it is (Framework: Next.js, Root Directory: ./). Click Deploy.
5. Open the URL Vercel gives you. The page should show
   `"message": "Hello from Python on Vercel"`. Also try `<your-url>/api/hello` directly.

From then on, every push to main redeploys automatically.

If the page shows "Python function failed" or /api/hello is a 404, send me the
build log (Vercel project, Deployments, the failed one, Build Logs).
