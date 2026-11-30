# Operação dos eventos

## Perfis explícitos

- **Coordenador:** acesso administrativo a eventos, espaços, inscrições, check-in,
  materiais, certificados, relatórios e perfis de outras contas.
- **Aluno:** catálogo, inscrições, participação EaD, materiais publicados e suas
  próprias horas e certificados.
- **Voluntário:** acesso às mesmas funções pessoais do aluno, com identificação
  explícita do perfil. Seu trabalho voluntário precisa ser vinculado à sessão e
  confirmado pelo coordenador para gerar horas e certificado de voluntário.

O cadastro público permite escolher aluno ou voluntário. Ninguém pode criar a
própria conta de coordenador. Alunos e voluntários não podem validar a própria
atuação ou presença presencial. Um coordenador
existente pode alterar os perfis em **Usuários e perfis**, respeitando as proteções
do coordenador inicial e de não remover o próprio acesso administrativo.

Para manter as contas e os clientes existentes, a API preserva `organizador` como
valor interno de coordenador e `participante` para aluno. `voluntario` é o terceiro
perfil. O perfil de acesso não substitui o registro de atuação em cada sessão.

## Capacidade e agenda

O número de vagas de uma sessão não pode ultrapassar a capacidade da sala. A
redução de capacidade da sessão ou do espaço é recusada se deixar lugares já
ocupados acima do novo limite. Entradas sem inscrição vinculadas à sessão também
ocupam lugares. Inscrições antigas com vagas incorretas ficam limitadas à capacidade
física nas novas reservas; cadastros históricos não são apagados automaticamente.

Em **Espaços → Encontrar um espaço livre**, informe início, término e lugares
necessários. A consulta retorna apenas espaços ativos e compatíveis, excluindo
sessões e bloqueios sobrepostos. A reserva é novamente validada ao salvar a sessão.
Horários adjacentes são permitidos: uma sessão pode começar quando outra termina.

Em **Bloqueios de agenda**, selecione um espaço e registre período e motivo. Não é
permitido bloquear um horário com sessão ou outro bloqueio. **Liberar período**
remove o bloqueio. O PostgreSQL serializa alterações de agenda, lotação, check-in e
inscrição usando o mesmo bloqueio transacional; SQLite testa as regras funcionais.

## Check-in por identificador individual

1. O participante entra em **Minhas inscrições → Ver identificador de check-in**.
2. O sistema gera um identificador aleatório, exclusivo daquela inscrição confirmada.
3. O organizador abre **Controle de presença → Validar check-in**, escolhe a sessão
   e informa o identificador apresentado na entrada.
4. A validação registra presença, responsável e horário. Ela usa a mesma janela da
   chamada manual, que abre 30 minutos antes do início por padrão.

O mecanismo é um identificador equivalente ao QR Code previsto no F09 do escopo.
Não usa câmera, NFC ou chip da carteirinha. Apenas a própria pessoa e o organizador
podem consultar o código. Não é permitido validar código de outra sessão, reutilizar
um código consumido ou registrar check-in de inscrição em espera/cancelada ou de
evento cancelado. Uma presença manual positiva também impede dupla contabilização.
Uma ausência previamente marcada pode ser corrigida pelo check-in, com justificativa
de auditoria. O código consumido não volta a funcionar após uma correção posterior.

Cancelar uma inscrição revoga seu identificador; uma reinscrição gera outro. Se já
há presença positiva, o organizador precisa corrigi-la antes do cancelamento. O
cancelamento pelo participante continua sujeito à janela anterior ao início.

## Preservação dos materiais

Após a validação de tipo/tamanho, novos uploads recebem uma cópia em
`materiais_arquivos`, no mesmo PostgreSQL dos demais registros. Reiniciar a aplicação
ou perder o cache em disco não elimina essa cópia. A exclusão de um material ou
evento remove também o conteúdo persistido. Rascunhos mantêm as mesmas permissões.

Na inicialização, arquivos antigos ainda acessíveis em disco são copiados para o
banco. Arquivos que já desapareceram da hospedagem não podem ser recuperados por
esta atualização e precisam ser enviados novamente. Um novo deploy não transporta
arquivos antigos do disco efêmero para a nova instância; para preservar um arquivo
antigo antes de um deploy, é preciso baixá-lo ou reenviá-lo previamente.

Os limites individuais continuam em 10 MB para fotos, 50 MB para slides e 20 MB
para documentos. O conteúdo consome a cota do banco. Para o volume da demonstração,
essa solução evita criar contas, credenciais ou serviços externos. Ela não substitui
backup e um banco persistente em operação: apagar ou expirar o banco também afeta
os arquivos guardados nele.

## Horas de participação

Em **Certificados → Horas de participação**, consulte a carga das sessões encerradas
com presença/atuação validada. Alunos e voluntários usam a mesma regra de evidência.
Cada usuário vê suas próprias informações; o organizador consulta todas.
Horários sobrepostos da mesma pessoa no mesmo evento são unidos, evitando contar
duas vezes uma sessão em que alguém foi aluno e voluntário. A carga corresponde à
duração programada com presença validada, não à medição de permanência por catraca.

O sistema registra as horas como subsídio para AC/APO. Não inventa conversão em
pontos, limites ou aprovação acadêmica, pois essas políticas não foram fornecidas.
Não há integração com Moodle ou outros sistemas acadêmicos.

## API e banco

- `GET /disponibilidade?inicio=&fim=&capacidade=` — organizador.
- `GET/POST /espacos/{id}/bloqueios` — organizador.
- `DELETE /bloqueios/{id}` — organizador.
- `GET /inscricoes/{id}/checkin` — dono ou organizador.
- `POST /checkins` com `sessao_id` e `codigo` — organizador.
- `GET /relatorios/horas?evento_id=` — autenticado, com isolamento por usuário.

As três novas tabelas são criadas na inicialização. Nenhuma coluna existente é
modificada e não é necessário apagar bancos já preenchidos. Em bancos PostgreSQL
criados pelo script antigo, a restrição `usuarios_papel_check` é atualizada
automaticamente para aceitar também voluntário, preservando as contas. O usuário
do banco precisa ser proprietário da tabela para esse ajuste. O script de
referência PostgreSQL também foi atualizado em `sql/init.sql`.
