# A2O LITE · Stats

`index.html` (site) + `scripts/update.py` (coleta) + GitHub Actions (roda a cada 1h, no minuto 0).

## Configuração
1. Suba os arquivos num repositório GitHub e ative *Settings > Pages* (main, root).
2. **MVs**: crie uma chave da YouTube Data API v3, salve como secret `YOUTUBE_API_KEY` e preencha os `id` dos vídeos em `config.json` (o código após `v=` na URL).
3. **Streams**: preencha `spotify_artist_id` em `config.json` (o código na URL do artista no Spotify). Os totais e o ganho diário por faixa vêm do kworb.net; álbuns e faixas vêm do Deezer.
4. Teste local: `python scripts/update.py` e depois `python -m http.server`.

## Charts: o que saber
- Cada chart é uma entrada em `config.json` (`urls` + `type` html/json). O script procura o nome do grupo em cada linha. O site mostra "Fora do chart", "Falha na coleta" ou "URL não configurada".
- Melon, Genie, FLO, Bugs e VIBE costumam bloquear IPs de fora da Coreia. Se aparecer "Falha na coleta", rode o `update.py` num PC/servidor com IP coreano e faça commit do `data.json`.
- O script respeita o robots.txt: sites que proíbem acesso automático (ex.: Melon) aparecem como "Falha na coleta". VIBE e FLO são páginas dinâmicas e podem não funcionar com a coleta simples.
- Em qualquer URL, `{today}` e `{yesterday}` viram a data (KST) no formato AAAAMMDD.
- Os endpoints dos sites coreanos não são oficiais e podem mudar.
