# Documentation deployment

The documentation uses VitePress, with Node.js 22 as the baseline. The add-on is still independently built with `make build-addon`.

## Local development

```sh
npm ci
npm run docs:dev
```

Open the local URL printed by VitePress. To preview the static production build:

```sh
npm run docs:build
npm run docs:preview
```

The output is `docs/.vitepress/dist`.

## Netlify

1. Import the Git repository in Netlify.
2. Choose the branch you want to publish (normally `main`).
3. The checked-in `netlify.toml` sets the build command to `npm run docs:build`, publish directory to `docs/.vitepress/dist`, and Node.js version to 22.
4. Deploy the site. Netlify builds the site at the root of its domain; no base URL change is necessary.

You can also deploy the locally built output directory manually.

## GitHub Pages

1. Push the repository to GitHub.
2. In the repository's **Settings → Pages → Build and deployment**, select **GitHub Actions** as the source.
3. Run **Deploy documentation** manually in the Actions tab. For automatic deployments on future pushes to `main`, add the repository Actions variable `DEPLOY_DOCS_TO_PAGES` with the value `true` under **Settings → Secrets and variables → Actions → Variables**. Leave it unset if you are using Netlify only.

The checked-in workflow builds and publishes the VitePress output. It uses the Pages configuration's base path via `DOCS_BASE`, so both project sites (such as `/anki-exam-mode/`) and custom domains work without editing the source.

For local testing of a project-site base:

```sh
DOCS_BASE=/anki-exam-mode/ npm run docs:build
DOCS_BASE=/anki-exam-mode/ npm run docs:preview
```

## Publishing details

- All public documentation is in English.
- Screenshots are reused from `docs/release/screenshots`.
- Release draft pages under `docs/release` are excluded from the documentation site.
- The site has no analytics or external search dependency. Search is indexed locally by VitePress.
- The public documentation is hosted at [https://anki-assessment-mode.netlify.app/](https://anki-assessment-mode.netlify.app/). Add the actual AnkiWeb code once the first release has been published.

For additional platform guidance, see [VitePress deployment documentation](https://vitepress.dev/guide/deploy).
