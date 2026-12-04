# Historical deployment caller fixture

`deploy-provenance-86-before.yml` is the exact caller used by the original #86
migration tests. It is not a deployable current caller or a scaffold source.

Its template is retained in Git at
`02af70001bf8085af860fd57f8d7e75ec96a89c7`:
`src/unaltraweb_mcp/scaffolds/common/.github/workflows/deploy.yml.tmpl`.
The original renderer substitutes only these finite historical values:

- workflow: `dosquartsdedocs/unaltraweb/.github/workflows/site-deploy.yml`;
- core/workflow revision: `02af70001bf8085af860fd57f8d7e75ec96a89c7`;
- PDF image:
  `ghcr.io/dosquartsdedocs/unaltraweb-manual-pdf@sha256:9e0b3a45753c170b795e9a9d6df61580085c113436beac5bf6c8de69b6562097`;
- Vega revision: `68c0b231402ae9485cc34ce530dc5239cb0ec194`.

The raw caller SHA256 remains
`a789870542614d5817d30ea4328c7d1ad38d27443c009c68a48ad5aaa3106b8e`.
Changing only its workflow revision to
`0845277b9ddd7c7b5bdcf5d6459846a1958970f3` produces the original reviewed hotfix:
`c632a548d0782867be20a2a52fe03469cf63066b7364bace77fd54a226cb3b18`.
Neither oracle is updated when the current package adds new caller fields.
