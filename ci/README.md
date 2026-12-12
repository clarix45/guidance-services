# CI workflow

`quality.yml` runs every suite, the smoke checks, the accessibility and PWA
checks, the dependency scan, and a short load budget.

GitHub only accepts a file at `.github/workflows/quality.yml` when the pushing
token has the `workflow` scope. This repository was published with a token that
has `repo`, `gist`, and `read:org`, so the file lives here until the scope is
added:

```bash
gh auth refresh -h github.com -s workflow
mkdir -p .github/workflows
git mv ci/quality.yml .github/workflows/quality.yml
git commit -m "Enable the CI workflow"
git push
```

Nothing else changes.
