# gTaskbar: ícones

Ícones para o gTaskbar. Os arquivos ficam em `icones/`; autor, licença e origem de cada um estão em `creditos.csv`.

**As marcas e os logotipos pertencem aos seus donos.** Este projeto não é afiliado a nenhum deles.
Se você é o autor ou o dono da marca e quer que um ícone saia, abra uma issue: o ícone sai.

## Como publicar um ícone

1. Coloque o PNG em `icones/`: de 256x256 a 1024x1024, até 2 MB, nome sem acento e sem espaço.
2. Acrescente a linha em `creditos.csv`: arquivo, nome do app, executáveis (separados por `;`, pode ficar vazio: o ícone aparece na loja, mas nunca como sugerido), autor, licença e link de origem.
3. Rode `python gerar_indice.py` nesta pasta. Sem autor, licença ou link de origem, nada é gravado.
4. Envie o `index.json` junto com o ícone.

Só o dono do repositório publica ícones.

---

Icons for gTaskbar. Author, license and source of each file are listed in `creditos.csv`.
All trademarks belong to their owners; this project is not affiliated with them. To request a removal, open an issue and the icon will be taken down.
