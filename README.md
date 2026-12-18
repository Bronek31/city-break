# City Break

Wyszukiwarka tanich weekendowych wyjazdów z Katowic: bezpośrednie loty z Katowic (KTW) i Krakowa (KRK),
które pasują do pracy (wyjazd w piątek po 16:00, powrót przed poniedziałkiem rano), z kosztem od drzwi do drzwi.

```
uv sync
uv run python -m citybreak.run          # skanuje ceny, zapisuje site/trips.json
uv run python -m http.server 8765 -d site
```
