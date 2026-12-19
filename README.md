# penpen-zzz

Mostra no terminal quanto uso ainda resta nos seus planos de IA, com um pinguim
em pixel art que reage ao que sobrou e dorme quando os tokens acabam.

```
Claude · dados de agora há pouco
5 horas  ██████████████████░░░░░░░  71% livre   renova em 2h 04min (sáb 19/12 04:40)
7 dias   ████████████████████████░  96% livre   renova em 3d 0h (ter 22/12 03:00)
ChatGPT (Codex) · dados de 12min atrás
5 horas  ███████████████████░░░░░░  75% livre   renova em 1h 23min (sáb 19/12 04:10)
```

O programa não acessa a internet nem credenciais.

## O que funciona

| Serviço | Suporte | Origem dos dados |
| --- | --- | --- |
| Claude (Pro e Max) | Painel e rodapé | JSON que o Claude Code envia à linha de status |
| ChatGPT, pelo Codex CLI | Painel | Registros locais em `~/.codex/sessions` |

- O suporte ao Codex segue o formato do código-fonte dele e foi testado só com
  dados de exemplo. É um formato interno, que pode mudar.
- O uso do ChatGPT no site ou no aplicativo não é medido.
- Os números só mudam quando você usa o Claude Code ou o Codex neste computador.

## Instalação

Requer Python 3.9 ou mais novo, em Linux, macOS ou WSL.

```sh
mkdir -p ~/.local/bin
ln -s "$PWD/penpen" ~/.local/bin/penpen
```

Para os dados do Claude, acrescente isto ao `~/.claude/settings.json`:

```json
"statusLine": {
  "type": "command",
  "command": "~/.local/bin/penpen --status",
  "refreshInterval": 60
}
```

Depois, rode `penpen`. Se o Codex usa outra pasta, defina `CODEX_HOME`.

## Mascote

```sh
penpen --mascote corpo    # corpo inteiro, 7 linhas
penpen --mascote cabeca   # só a cabeça, 5 linhas (padrão)
```

A expressão dele acompanha a janela com menos uso livre:

| Uso livre | Expressão |
| --- | --- |
| Mais de 75% | Feliz, com o bico aberto |
| Mais de 50% | Tranquilo |
| Mais de 20% | Cansado, com as pálpebras caídas |
| Mais de 5% | Preocupado, com olhos vermelhos e suor |
| 5% ou menos | Desesperado, de olhos apertados e com lágrimas |
| Acabou | Deitado, dormindo até a janela renovar |

Para ver todas, rode `penpen --expressoes`.

A escolha vale para o painel e para o rodapé e fica em `~/.config/uso-ia.json`.

## Testes

```sh
python3 -m unittest
```

## Licença e aviso

O código está sob a [licença MIT](LICENSE).

Este é um projeto de fã, gratuito e não oficial. O mascote é inspirado no Pen Pen,
de *Evangelion*, personagem que pertence à khara e aos demais detentores dos
direitos; a licença MIT não cobre o personagem. O projeto não tem vínculo com a
khara, a Anthropic ou a OpenAI, nem é endossado por elas.
