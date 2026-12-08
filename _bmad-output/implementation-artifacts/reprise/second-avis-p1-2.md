# Second avis — P1.2 (commit 7301660, base e46b8a7)

Aucun high, aucun medium. 218 tests ciblés verts. Budget tenu sur 300 tirages ; `neutraliser` et `cadrer_message` identiques à `main` (fuzz 20 000).

- low · `cadrage.py:79-90` (`_SOSIES` sans U+0280 « ʀ ») · `ᴘɪʟᴏᴛᴀɢᴇ-ᴍᴇᴍᴏɪʀᴇ-FIN` échappe à `neutraliser_memoire` ; impact borné (la fermeture reste liée au nonce exact), défense en profondeur ; le même ajout vaut pour `neutraliser`.
- low · `memoire.py:40-57` (`parser_frontmatter`) · avec CRLF, le frontmatter garde un `\r` final et le corps ses `\r\n`.
- À l'intégration (P1.4, P1.6) : nonce tiré à chaque appel, jamais réutilisé.
