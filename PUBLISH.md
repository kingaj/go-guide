# Publishing this to GitHub Pages

Five minutes, start to finish. Run these from inside this folder.

## 1. Make it a Git repository

```bash
git init -b main
git add .
git commit -m "Go for Java Developers — 12-week guide"
```

## 2. Create the repo on GitHub

**With the GitHub CLI** (`brew install gh` / `sudo apt install gh`, then `gh auth login`):

```bash
gh repo create go-guide --public --source=. --remote=origin --push
```

**Or by hand:** create an empty repo named `go-guide` at https://github.com/new
(no README, no .gitignore — this folder already has them), then:

```bash
git remote add origin https://github.com/YOUR-USERNAME/go-guide.git
git push -u origin main
```

## 3. Turn on Pages

In the repo: **Settings → Pages → Build and deployment → Source → GitHub Actions**.

That's the only click. The workflow in `.github/workflows/deploy.yml` runs on every push to
`main` and publishes the `public/` folder.

## 4. Wait ~60 seconds

Watch it in the **Actions** tab. When the run goes green, your site is live at:

```
https://YOUR-USERNAME.github.io/go-guide/
```

The PDF sits next to it at `https://YOUR-USERNAME.github.io/go-guide/Go-for-Java-Developers.pdf`.

Update the two `YOUR-USERNAME` placeholders in `README.md` once you know the URL.

---

## Later: changing the content

```bash
# edit any file in content/
make            # rebuilds public/index.html and the PDF
git add -A && git commit -m "Update week 7" && git push
```

The push redeploys automatically.

## Troubleshooting

**Actions tab shows "Pages not enabled"** — you skipped step 3. Set the source to GitHub
Actions, then re-run the failed workflow from the Actions tab.

**404 after a green deploy** — Pages can take a minute on the very first publish. Also check
the URL casing; it must match your repo name exactly.

**`make` fails on WeasyPrint** — the PDF renderer needs system libraries:
`sudo apt-get install libpango-1.0-0 libpangoft2-1.0-0` on Ubuntu, `brew install pango` on
macOS. You can skip it entirely with `make site` if you only want the HTML.

**Want a custom domain** — add a `public/CNAME` file containing just your domain
(`go.example.com`), push, then point a DNS CNAME record at `YOUR-USERNAME.github.io`.

**Want it private** — use `--private` instead of `--public` in step 2. Note that GitHub Pages
for private repos requires a paid plan; on the free plan the repo must be public for the site
to be reachable.
