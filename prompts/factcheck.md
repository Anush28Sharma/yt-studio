# Fact-check prompt

Check this script before it is recorded.

1. List every factual claim: numbers, prices, features of named tools, legal points and "studies show" statements.
2. For each claim, find a current primary source (the tool's own docs or pricing page, an official body, a named study). Open the page; a search snippet is not a source.
3. Mark each claim:
   - **OK**, with the source URL
   - **SOFTEN**, if it is directionally true but the wording overstates it. Give the safer wording.
   - **CUT**, if no source supports it
4. Flag any tool feature or price that may have changed. These go stale fastest.
5. Save the result to `episodes/<ep>/factcheck.md`. The script is not ready to record until every claim is OK or rewritten.
