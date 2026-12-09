# monize-fund-prices

Pages HTML statiques de cours (VL) pour les fonds non couverts par Yahoo Finance.
Utilisees par le provider `html_table` de [Monize](https://github.com/multinet33/monize).

## Fonctionnement

```
Boursorama API ──┐
                 ├──> update-funds.py ──> funds/*.html ──> GitHub Pages / raw URL
Quantalys     ───┘                                              │
                                                                 ▼
                                                     Monize html_table provider
```

**Sources de donnees :**

| Fonds | ISIN | Source | Donnees |
|---|---|---|---|
| CamGestion Active 100 | FR0007006929 | Boursorama (`MP-803231`) | ~10 ans de VL |
| R-co OPAL Absolu | FR0007027404 | Boursorama (`MP-803544`) | ~10 ans de VL |
| R-co Strategie Club | FR0010287094 | Boursorama (`MP-807155`) | ~10 ans de VL |
| La Poste ISR Obligations U | FR0010431205 | Quantalys (`16910`) | ~3 ans de VL |
| La Poste ISR Actions 100 U | FR0010431213 | Quantalys (`16911`) | ~3 ans de VL |
| La Poste ISR Actions 30 U | FR0010431304 | Quantalys (`16912`) | ~3 ans de VL |
| La Poste ISR Monetaire U | FR0010431312 | Quantalys (`16913`) | ~1 an de VL |

## Mise a jour automatique

Le workflow GitHub Action (`.github/workflows/update-fund-prices.yml`) s'execute :
- **Tous les jours ouvrables a 20h UTC** (apres la cloture des marches europeens)
- **Manuellement** depuis l'onglet Actions du repo

Il lance `update-funds.py`, qui :
1. Recupere les VL depuis Boursorama (API `GetTicksEOD`) et Quantalys (`legal-doc`)
2. Genere un fichier HTML par fonds dans `funds/`
3. Commit et push si les donnees ont change

## URLs pour Monize

Dans Monize, configurer le provider `html_table` de chaque titre avec l'URL raw GitHub :

```
https://raw.githubusercontent.com/<user>/monize-fund-prices/main/funds/<ISIN>.html
```

Exemple :
```
https://raw.githubusercontent.com/multinet33/monize-fund-prices/main/funds/FR0007006929.html
```

## Format des pages

Chaque page contient un tableau HTML minimal que le parser `html_table` reconnait nativement :

```html
<table>
  <thead><tr><th>Date</th><th>Close</th></tr></thead>
  <tbody>
    <tr><td>2024-01-02</td><td>27.57</td></tr>
    ...
  </tbody>
</table>
```

- En-tetes : `Date` + `Close` (reconnus par `mapHeader()` dans `html-table-quote.headers.ts`)
- Dates : `YYYY-MM-DD`
- Valeurs : separateur decimal `.` (point)
- Attribut `data-updated` sur `<body>` : timestamp de derniere generation

## Installation

```bash
# 1. Creer le repo sur GitHub
gh repo create monize-fund-prices --public --clone
cd monize-fund-prices

# 2. Copier les fichiers
cp -r <source>/update-funds.py .
cp -r <source>/.github .
mkdir -p funds

# 3. Premier run local
python3 update-funds.py

# 4. Commit et push
git add .
git commit -m "feat: initial fund price pages"
git push

# 5. Verifier que l'Action est activee
gh workflow list
```

Le workflow a besoin de `contents: write` pour commiter — c'est le cas par defaut
pour les Actions du propre repo.

## Ajouter un fonds

1. Trouver le code Boursorama (`MP-XXXXXX`) ou l'ID Quantalys :
   ```bash
   # Boursorama
   curl -s "https://www.boursorama.com/recherche/ajax?query=<ISIN>" | grep -oP 'MP-\d+'

   # Quantalys (scanner les IDs proches si besoin)
   curl -s "https://legal-doc.quantalys.com/Fonds/<ID>" | grep '<title>'
   ```

2. Ajouter l'entree dans `BOURSORAMA_FUNDS` ou `QUANTALYS_FUNDS` dans `update-funds.py`

3. Lancer manuellement : `python3 update-funds.py`

4. Commit, push, configurer l'URL dans Monize

## Notes

- **CamGestion Active 100** (FR0007006929) : plus de VL apres juin 2025, fonds probablement absorbe/liquide
- **Boursorama Serenite Coupon Mars 2025** (FR001400EDJ6) : produit structure arrive a echeance le 06/03/2025, pas de VL a suivre
- Le cache Monize `html_table` est de 5 minutes — les pages ne changent qu'une fois par jour, le cache suffit largement
- Quantalys fournit des donnees de performance indexee (base 100), converties en VL reelle via la VL courante

## Limitation : Quantalys et GitHub Actions

Quantalys bloque les IPs des datacenters (les runners GitHub Actions recoivent un **403**).
Les 4 fonds La Poste ne sont donc **pas mis a jour automatiquement** par l'Action.

Les fichiers HTML initiaux (dans `funds/`) restent en place et ne sont pas ecrases en cas
d'echec. Pour les rafraichir :

```bash
# Depuis une machine locale (non-datacenter)
git clone https://github.com/multinet33/monize-fund-prices.git
cd monize-fund-prices
python3 update-funds.py
git add funds/
git commit -m "chore: refresh La Poste fund prices"
git push
```

Les 3 fonds Boursorama sont eux mis a jour normalement par l'Action.
