# Como publicar esta wiki no GitHub

Os arquivos em `docs/wiki/` são as páginas da Wiki do GitHub.
Para publicá-los, execute uma vez na sua máquina local:

```bash
# Clone o repositório da wiki (é um git repo separado)
git clone https://github.com/kaiofelixdeoliveira/finoffer.wiki.git /tmp/finoffer-wiki
cd /tmp/finoffer-wiki

# Copie os arquivos (exceto este README)
cp <caminho-do-repo>/docs/wiki/Home.md .
cp <caminho-do-repo>/docs/wiki/Configuracao-do-Ambiente.md .
cp <caminho-do-repo>/docs/wiki/Guia-de-Contribuicao.md .
cp <caminho-do-repo>/docs/wiki/Arquitetura.md .
cp <caminho-do-repo>/docs/wiki/Branch-Strategy-e-CI.md .
cp <caminho-do-repo>/docs/wiki/ADRs-e-RFCs.md .
cp <caminho-do-repo>/docs/wiki/Ticket-Tree.md .

# Commit e push
git add .
git commit -m "docs: publicar wiki inicial do FinOffer"
git push origin master
```

A wiki ficará disponível em:
https://github.com/kaiofelixdeoliveira/finoffer/wiki

## Manutenção

Para atualizar a wiki, edite os arquivos em `docs/wiki/` no repositório principal
e repita o processo de cópia acima. O repositório da wiki não tem CI — push direto.
