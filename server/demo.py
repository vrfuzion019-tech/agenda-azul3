"""Dados inteiramente fictícios. Só usar em banco isolado."""

from datetime import timedelta

from .domain import now, refund_for

people = [
    "Mariana Alves",
    "Ana Beatriz",
    "Camila Santos",
    "Juliana Rocha",
    "Patrícia Lima",
    "Fernanda Dias",
    "Renata Costa",
    "Bianca Nunes",
    "Gabriela Souza",
    "Isabela Martins",
    "Rafaela Araújo",
    "Bruna Ferreira",
    "Larissa Oliveira",
    "Amanda Melo",
    "Beatriz Ribeiro",
    "Carolina Pires",
    "Luana Campos",
    "Priscila Silva",
    "Letícia Moreira",
    "Tatiana Gomes",
    "Adriana Freitas",
    "Sandra Oliveira",
    "Aline Castro",
    "Daniela Cruz",
    "Ingrid Cardoso",
    "Natália Soares",
    "Vanessa Lopes",
    "Mônica Reis",
    "Flávia Pereira",
    "Alice Carvalho",
]
groups = [
    "Visitas • Pavilhão A",
    "Grupo Esperança",
    "Visitas • Ala 2",
    "Grupo União",
    "Visitas • Pavilhão B",
    "Grupo Família",
    "Visitas • Ala 3",
]


async def populate(c):
    if await c.fetchval("select exists(select 1 from customers)"):
        return
    base = now().replace(hour=0, minute=0, second=0, microsecond=0)
    ids = [
        await c.fetchval(
            "insert into customers(name,phone) values($1,$2) returning id",
            n,
            f"+551190000{i:04d}",
        )
        for i, n in enumerate(people)
    ]
    for d, count in enumerate([8, 12, 7, 17, 13, 18, 14, 24, 15, 10, 6, 8, 4, 2, 2]):
        offset = d - 7
        for i in range(count):
            stamp = base + timedelta(days=offset, hours=8, minutes=i * 35)
            # Inclui o próximo disparo mesmo em consultas fora do expediente.
            if offset == 1 and i == 0:
                stamp = base + timedelta(days=1, hours=7, minutes=30)
            old = stamp < now()
            state = (
                "sent"
                if old
                else ("linked" if i % 6 < 4 else "form" if i % 6 == 4 else "unpaid")
            )
            if offset == 0 and i in [3, 9, 16, 22] and old:
                state = "expired"
            if not old and offset == 0 and stamp - now() < timedelta(minutes=45):
                state = "linked"
            mode = ["clock", "ok", "closed"][i % 3]
            price = (6000, 7000, 7500, 6000)[i % 4]
            pos = (i * 7 + d) % 41 + 1 if old and offset < 0 else None
            created = stamp - timedelta(hours=25 if price == 6000 else 1)
            await c.execute(
                """insert into bookings(customer,created,scheduled,price,paid,state,group_name,mode,
            guide,trigger_text,body,consent,pulse,finished,position,refund)
            values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16)""",
                ids[(i + offset) % len(ids)],
                created,
                stamp,
                price,
                created if state != "unpaid" else None,
                state,
                groups[i % len(groups)],
                mode,
                1234567 if mode == "ok" else None,
                "OK" if mode == "ok" else None,
                "Solicito minha senha de visita, por favor.",
                created if state not in ("unpaid", "form") else None,
                now() if state == "linked" and i % 7 != 4 else None,
                stamp if state == "sent" else None,
                pos,
                refund_for(price, pos) if pos else 0,
            )
