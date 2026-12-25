# Campus Event Hub

A static, frontend-only website: no build step, no dependencies, no server.
The whole site is one file: `index.html`.

## Run locally
Open `index.html` in a browser, or run `python3 -m http.server` in this folder.

## Deploy (publish directory is the folder root, build command is empty)
- **Vercel:** Add New Project, import the repo (or run `npx vercel` in this folder). Framework preset: Other.
- **Render:** New, Static Site, connect the repo. Build command: leave empty. Publish directory: `.`
- **GitHub Pages:** push to a repo, Settings, Pages, deploy from branch `main` and folder `/ (root)`.
- **Netlify / Cloudflare Pages:** drag the folder into the dashboard, or connect the repo with no build command.

## Edit content
Events are in the `E` array and categories and colors in the `T` array, both near the top of the `<script>` in `index.html`.

## Limits of this prototype
Registrations are saved in the visitor's own browser (localStorage) only. Organizers receive nothing, and seat counts are not shared between visitors. A real launch needs a backend (a database and an API) for registrations.

## Placeholders to replace
- Logo: the "M" mark in the header and preloader is an inline SVG placeholder (search for `viewBox="0 0 48 48"`).
- Colors: each category's palette is in the `T` array. Fonts: Anton (display) and Bricolage Grotesque (body) from Google Fonts.
- The extra events generated right after the `E` array (marked "Placeholder") exist only to show scale. Delete that block with real data.

## Event card carousel
Each category shows its event cards in a 3D circular carousel (plain JS, no framework). Tuning values are in the `CFG` object near the end of the script: `cardWidth`, `gap`, `tilt`, `perspective`, `speed`, `direction`, `momentum`, `snap`, `pauseOnHover`, `focusOnClick`, `parallax`, `depthFade`, `innerShade`.
