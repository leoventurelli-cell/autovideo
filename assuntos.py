"""Lista de assuntos escolhidos a dedo: reais, com artigo na Wikipédia e muitas fotos livres.

Uma linha por assunto:  nome (artigo em português) | nome em inglês (artigo em inglês e nome das fotos) | nome científico
O programa pula sozinho o que saiu nos últimos 30 dias ou não tem foto nova. Para acrescentar, é só pôr mais uma linha.
"""


def _ler(texto: str) -> list[dict]:
    saida = []
    for linha in texto.strip().splitlines():
        p = [x.strip() for x in linha.split("|")] + ["", ""]
        saida.append({"nome": p[0], "nome_en": p[1] or p[0], "cientifico": p[2]})
    return saida


ANIMAIS = _ler("""
Axolote | Axolotl | Ambystoma mexicanum
Ornitorrinco | Platypus | Ornithorhynchus anatinus
Aye-aye | Aye-aye | Daubentonia madagascariensis
Ocapi | Okapi | Okapia johnstoni
Pangolim | Pangolin | Manis
Narval | Narwhal | Monodon monoceros
Saiga | Saiga antelope | Saiga tatarica
Bico-de-sapato | Shoebill | Balaeniceps rex
Dragão-de-komodo | Komodo dragon | Varanus komodoensis
Rato-toupeira-pelado | Naked mole-rat | Heterocephalus glaber
Camarão-louva-a-deus | Mantis shrimp | Odontodactylus scyllarus
Lontra-gigante | Giant otter | Pteronura brasiliensis
Kakapo | Kakapo | Strigops habroptilus
Ave-lira | Lyrebird | Menura novaehollandiae
Tuatara | Tuatara | Sphenodon punctatus
Tamanduá-bandeira | Giant anteater | Myrmecophaga tridactyla
Lobo-guará | Maned wolf | Chrysocyon brachyurus
Casuar | Cassowary | Casuarius casuarius
Gavial | Gharial | Gavialis gangeticus
Poraquê | Electric eel | Electrophorus electricus
Diabo-da-tasmânia | Tasmanian devil | Sarcophilus harrisii
Morcego-vampiro | Vampire bat | Desmodus rotundus
Coala | Koala | Phascolarctos cinereus
Cigana (ave) | Hoatzin | Opisthocomus hoazin
""")
MAR = _ler("""
Caranguejo-aranha-gigante | Japanese spider crab | Macrocheira kaempferi
Tubarão-duende | Goblin shark | Mitsukurina owstoni
Tubarão-cobra | Frilled shark | Chlamydoselachus anguineus
Bathynomus giganteus | Giant isopod | Bathynomus giganteus
Celacanto | Coelacanth | Latimeria chalumnae
Peixe-lua | Ocean sunfish | Mola mola
Dragão-marinho-folhado | Leafy seadragon | Phycodurus eques
Tubarão-da-Groenlândia | Greenland shark | Somniosus microcephalus
Polvo-de-anéis-azuis | Blue-ringed octopus | Hapalochlaena
Nautilus | Nautilus | Nautilus pompilius
Tubarão-baleia | Whale shark | Rhincodon typus
Regaleco | Oarfish | Regalecus glesne
""")
LUGARES = _ler("""
Salar de Uyuni | Salar de Uyuni
Socotra | Socotra
Pamukkale | Pamukkale
Calçada dos Gigantes | Giant's Causeway
Zhangjiajie | Zhangjiajie
Antelope Canyon | Antelope Canyon
Lago Natron | Lake Natron
Depressão de Danakil | Danakil Depression
Capadócia | Cappadocia
Meteora | Meteora
Ilha Hashima | Hashima Island
Pripyat | Pripyat
Kolmanskop | Kolmanskop
Centralia (Pensilvânia) | Centralia Pennsylvania
Kawah Ijen | Ijen
Lago Hillier | Lake Hillier
Surtsey | Surtsey
Tristão da Cunha | Tristan da Cunha
Derinkuyu | Derinkuyu
Monte Roraima | Mount Roraima
Craco | Craco
Bodie (Califórnia) | Bodie California
Grande Fonte Prismática | Grand Prismatic Spring
Cratera de Darvaza | Darvaza gas crater
""")
BRASIL = _ler("""
Lençóis Maranhenses | Lençóis Maranhenses
Ilha da Queimada Grande | Ilha da Queimada Grande
Encontro das Águas | Meeting of Waters
Fordlândia | Fordlândia
Serra da Capivara | Serra da Capivara
Jalapão | Jalapão
Chapada Diamantina | Chapada Diamantina
Gruta do Lago Azul | Gruta do Lago Azul
Paranapiacaba | Paranapiacaba
Teatro Amazonas | Amazon Theatre
Atol das Rocas | Atol das Rocas
Cânion Itaimbezinho | Itaimbezinho
Vale da Lua | Vale da Lua
Parque Estadual de Vila Velha | Vila Velha Paraná
""")
HISTORIA = _ler("""
Navio Vasa | Vasa ship
Exército de Terracota | Terracotta Army
Zeppelin | Graf Zeppelin
Múmia de Ötzi | Ötzi
Biblioteca de Celso | Library of Celsus
Titanic | RMS Titanic
Torre de Pisa | Leaning Tower of Pisa
Batalha das Toninhas | Spruce Goose
Muralha da China | Great Wall of China
Pompeia | Pompeii
Pedra de Roseta | Rosetta Stone
Coliseu | Colosseum
Voo da Apollo 13 | Apollo 13
Catacumbas de Paris | Catacombs of Paris
Chan Chan | Chan Chan
""".replace("Batalha das Toninhas | Spruce Goose", "Hughes H-4 Hercules | Spruce Goose"))
CONSTRUCOES = _ler("""
Göbekli Tepe | Göbekli Tepe
Machu Picchu | Machu Picchu
Sacsayhuamán | Sacsayhuamán
Newgrange | Newgrange
Angkor Wat | Angkor Wat
Petra | Petra
Lalibela | Lalibela
Stonehenge | Stonehenge
Sigiriya | Sigiriya
Puma Punku | Pumapunku
Borobudur | Borobudur
Templo de Kailasa | Kailasa Temple Ellora
Chand Baori | Chand Baori
Teotihuacan | Teotihuacan
Panteão (Roma) | Pantheon Rome
""")
MISTERIOS = _ler("""
Linhas de Nazca | Nazca Lines
Máquina de Anticítera | Antikythera mechanism
Manuscrito Voynich | Voynich manuscript
Moai | Moai
Esferas de pedra da Costa Rica | Stone spheres of Costa Rica
Castelo de Bran | Bran Castle
Castelo de Edimburgo | Edinburgh Castle
Torre de Londres | Tower of London
Richat | Richat Structure
Racetrack Playa | Racetrack Playa
Mary Celeste | Mary Celeste
Winchester Mystery House | Winchester Mystery House
Ilha das Bonecas | Isla de las Muñecas
Capela dos Ossos | Capela dos Ossos
Olho do Saara | Richat Structure
Planície dos Jarros | Plain of Jars
Disco de Festo | Phaistos Disc
Castelo de Houska | Houska Castle
""".replace("Olho do Saara | Richat Structure\n", ""))

CATEGORIAS = [("animais", ANIMAIS), ("lugares do mundo", LUGARES), ("história", HISTORIA), ("mistérios", MISTERIOS),
              ("lugares do Brasil", BRASIL), ("criaturas do mar", MAR), ("construções antigas", CONSTRUCOES)]

# (tema, linha 1 na tela, linha 2 na tela, itens do MAIS curioso para o menos; os 5 primeiros disponíveis entram)
RANKINGS = [
    ("lugares do mundo onde é proibido ou muito difícil entrar", "5 LUGARES QUASE", "PROIBIDOS", _ler("""
Ilha da Queimada Grande | Ilha da Queimada Grande
Caverna de Lascaux | Lascaux
Surtsey | Surtsey
Silo Global de Sementes de Svalbard | Svalbard Global Seed Vault
Pripyat | Pripyat
Santuário de Ise | Ise Grand Shrine
Atol das Rocas | Atol das Rocas
Uluru | Uluru""")),
    ("animais com superpoderes reais", "5 ANIMAIS COM", "SUPERPODERES", _ler("""
Axolote | Axolotl | Ambystoma mexicanum
Poraquê | Electric eel | Electrophorus electricus
Rato-toupeira-pelado | Naked mole-rat | Heterocephalus glaber
Camarão-louva-a-deus | Mantis shrimp | Odontodactylus scyllarus
Ornitorrinco | Platypus | Ornithorhynchus anatinus
Ave-lira | Lyrebird | Menura novaehollandiae
Águia-pescadora | Osprey | Pandion haliaetus
Camaleão | Chameleon | Chamaeleonidae""")),
    ("cidades que foram abandonadas", "5 CIDADES", "ABANDONADAS", _ler("""
Pripyat | Pripyat
Ilha Hashima | Hashima Island
Kolmanskop | Kolmanskop
Craco | Craco
Bodie (Califórnia) | Bodie California
Fordlândia | Fordlândia
Humberstone | Humberstone
Oradour-sur-Glane | Oradour-sur-Glane""")),
    ("criaturas mais estranhas do mar", "5 CRIATURAS DO MAR", "MUITO ESTRANHAS", _ler("""
Tubarão-duende | Goblin shark | Mitsukurina owstoni
Dragão-marinho-folhado | Leafy seadragon | Phycodurus eques
Bathynomus giganteus | Giant isopod | Bathynomus giganteus
Caranguejo-aranha-gigante | Japanese spider crab | Macrocheira kaempferi
Peixe-lua | Ocean sunfish | Mola mola
Celacanto | Coelacanth | Latimeria chalumnae
Tubarão-cobra | Frilled shark | Chlamydoselachus anguineus""")),
    ("construções antigas que impressionam engenheiros", "5 CONSTRUÇÕES QUE", "IMPRESSIONAM", _ler("""
Göbekli Tepe | Göbekli Tepe
Sacsayhuamán | Sacsayhuamán
Lalibela | Lalibela
Templo de Kailasa | Kailasa Temple Ellora
Derinkuyu | Derinkuyu
Sigiriya | Sigiriya
Newgrange | Newgrange
Petra | Petra""")),
    ("animais mais resistentes do planeta", "5 ANIMAIS MAIS", "RESISTENTES", _ler("""
Tardigrada | Tardigrade | Tardigrada
Pinguim-imperador | Emperor penguin | Aptenodytes forsteri
Camelo-bactriano | Bactrian camel | Camelus bactrianus
Tubarão-da-Groenlândia | Greenland shark | Somniosus microcephalus
Texugo-do-mel | Honey badger | Mellivora capensis
Boi-almiscarado | Muskox | Ovibos moschatus
Raposa-do-ártico | Arctic fox | Vulpes lagopus""")),
    ("lugares do Brasil que parecem de outro planeta", "BRASIL: 5 LUGARES", "DE OUTRO MUNDO", _ler("""
Lençóis Maranhenses | Lençóis Maranhenses
Monte Roraima | Mount Roraima
Encontro das Águas | Meeting of Waters
Gruta do Lago Azul | Gruta do Lago Azul
Jalapão | Jalapão
Vale da Lua | Vale da Lua
Cânion Itaimbezinho | Itaimbezinho
Serra da Capivara | Serra da Capivara""")),
    ("lugares com fama de assombrados", "5 LUGARES COM FAMA", "DE ASSOMBRADOS", _ler("""
Torre de Londres | Tower of London
Castelo de Edimburgo | Edinburgh Castle
Winchester Mystery House | Winchester Mystery House
Castelo de Houska | Houska Castle
Ilha das Bonecas | Isla de las Muñecas
Stanley Hotel | Stanley Hotel
Castelo de Leap | Leap Castle
Eastern State Penitentiary | Eastern State Penitentiary""")),
    ("animais que quase ninguém conhece", "5 ANIMAIS QUE VOCÊ", "NÃO CONHECE", _ler("""
Aye-aye | Aye-aye | Daubentonia madagascariensis
Ocapi | Okapi | Okapia johnstoni
Saiga | Saiga antelope | Saiga tatarica
Bico-de-sapato | Shoebill | Balaeniceps rex
Fossa (animal) | Fossa | Cryptoprocta ferox
Gerenuk | Gerenuk | Litocranius walleri
Babirussa | Babirusa | Babyrousa
Kakapo | Kakapo | Strigops habroptilus""")),
    ("lagos mais estranhos do mundo", "5 LAGOS MAIS", "ESTRANHOS", _ler("""
Lago Natron | Lake Natron
Lago Hillier | Lake Hillier
Grande Fonte Prismática | Grand Prismatic Spring
Mar Morto | Dead Sea
Lago Baikal | Lake Baikal
Kelimutu | Kelimutu
Lago Retba | Lake Retba
Plitvice | Plitvice""")),
    ("aves mais inacreditáveis da natureza", "5 AVES", "INACREDITÁVEIS", _ler("""
Casuar | Cassowary | Casuarius casuarius
Bico-de-sapato | Shoebill | Balaeniceps rex
Ave-lira | Lyrebird | Menura novaehollandiae
Harpia | Harpy eagle | Harpia harpyja
Kiwi (ave) | Kiwi bird | Apteryx
Cigana (ave) | Hoatzin | Opisthocomus hoazin
Quebra-ossos | Bearded vulture | Gypaetus barbatus""")),
    ("vulcões mais curiosos do mundo", "5 VULCÕES MAIS", "CURIOSOS", _ler("""
Ol Doinyo Lengai | Ol Doinyo Lengai
Monte Érebo | Mount Erebus
Kawah Ijen | Ijen
Stromboli | Stromboli
Kilauea | Kilauea
Parícutin | Parícutin
Erta Ale | Erta Ale
Surtsey | Surtsey""")),
]
