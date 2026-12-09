# Second avis — P1.7 (94c98af)

Base à jour. Lecture seule, sondes exécutées sur `Session.traiter_ligne` et `outils.verifier`.

1. medium · `memoire/stockage.py:301, 303, 357, 359` via `mcp/outils.py:250, 307` · messages d'erreur qui recopient la valeur reçue (`annule`, `scope`, `cible`, jusqu'à 500 car.) ; `_refus` ne masque que chemins et Traceback. Aucun test.
2. medium · `mcp/cli.py:55-60` · redirection `sys.stdout = sys.stderr` et capture de `sys.stdout.buffer` jamais testées.
3. low · `mcp/protocole.py:121-131` · notification malformée → réponse `-32600` à `id: null`, contraire à la docstring.
4. low · `mcp/protocole.py:203-204` · seuls `BrokenPipe` et `ConnectionResetError` rendent 0 ; autre `OSError` à l'écriture → trace, code 1.
5. low · `mcp/outils.py:300`, `memoire/records.py:21` · PyYAML chargé au premier appel d'outil via `memoire.api` (acceptable avec `--group outils`, D-P1-6).

Vérifié sans constat : lecture bornée, CRLF, UTF-8, fin de flux ; id typés, lots, notifications ; `initialize` et `clientInfo` hostile ; `verifier` sans exception non typée (10 cas) ; refus de `..`, `C:`, `\` ; schémas minimaux, `readOnlyHint` ; isolement des tests.
