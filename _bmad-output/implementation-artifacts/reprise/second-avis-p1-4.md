# Second avis — P1.4 (commit 56fc096, base 134c395)

Aucun high. 48 tests ciblés verts, 1 sauté (lien symbolique).

- medium · `index.py:510-517` · `LIMIT 50` : correspondances au-delà de 50 perdues sans compteur dans `omis` (60 fiches → 47 rendues, `budget: 3`, 10 sans trace).
- low · `index.py:420` · fichier réécrit à taille identique avec mtime restauré jamais réindexé (conforme à R18 ; `os.replace` change le mtime en usage réel).
- low · `index.py:510-517` · `ttl_days` non appliqué par `chercher` : fiche expirée rendue en `search`, exclue de `context_pack`.
- low · `index.py:449-451` · requête en `OR` : bruit, pas de faille ; aucune syntaxe FTS5 injectable (sondes).
- low · `index.py:65-69` · lien sur `state/` ou `history/` : compteur `lien` silencieux en portée par défaut.
- RAS : filtre de secrets avant indexation, flags sans texte libre, `projet` hostile refusé, `DatabaseError` seule rattrapée, `chemin_sur` équivalent à `stockage._chemin`, nonce par appel, budget sur le texte cadré entier.
