from json import dumps, loads
from secrets import SystemRandom
from dkg import *
from position import CEO_TOKEN

N = 10
t = 5
D = DKG(N, t)

AD = "CEO position change request"
DC = "BoardAppeal1"


class Server:
	def __init__(self):
		self.clients = []
		self.appeals = 0

	def parse_share(self, share):
		return share_from_json(share, N)


class Client:
	def __init__(self, name, skey=None, user=False):
		self.name = name
		self.user = user
		self.skey = skey

	def decryptionsharegen(self, dc, ad, ctxt):
		if self.user:
			return S.parse_share(loads(input()))
		return D.decryptionsharegen(self.skey, ctxt, ad.encode(), dc.encode())


S = Server()
X, pkc, skis = D.keygen()
names = [
	"Azhagamma",
	"Charles Shobharaj",
	"Sagar Alias Jackie",
	"Babu",
	"Sabu",
	"Shaji",
	"Soman",
	"Kelu",
	"Koran",
	"Chirutha",
]

SR = SystemRandom()
S.clients = [Client(name, skis[i]) for i, name in enumerate(names)]
enc_token = D.encrypt(X, CEO_TOKEN.encode(), AD.encode())

queries = 0
try:
	while queries < 12:
		query = loads(input())
		option = query["option"]

		if option == "register":
			name = query["name"]
			S.clients.append(Client(name, user=True))
			print(dumps({"registered": name}))

		elif option == "request_board_appeal":
			S.appeals += 1
			if S.appeals < 11:
				DC = f"BoardAppeal{S.appeals}"
				interested_parties = SR.sample(S.clients, t - 1)
				votes = [
					share_to_json(ip.decryptionsharegen(DC, AD, enc_token))
					for ip in interested_parties
				]
				print(
					dumps(
						{
							"interested_parties": [
								ip.name for ip in interested_parties
							],
							"votes": votes,
						}
					)
				)
			else:
				print(dumps({"error": "maximum appeals reached"}))

		elif option == "unanimous_approval":
			shares = query["decryption_shares"]
			if type(shares) is not list or len(shares) > N:
				print(dumps({"error": "invalid share count"}))
				queries += 1
				continue
			if len(shares) < t:
				print(dumps({"error": "not enough shares"}))
				queries += 1
				continue
			dsis = [S.parse_share(share) for share in shares]
			try:
				D.validatedecryptionshares(
					X, enc_token, AD.encode(), DC.encode(), dsis, pkc
				)
			except D.InvlalidDecryptionSharesError as e:
				print(dumps({"error": "invalid_decryption_shares", "blame": e.blame}))
			else:
				token = D.decrypt(dsis[: D.t], enc_token, AD.encode()).decode()
				print(dumps({"decrypted_token": token}))

		else:
			print(dumps({"error": "unexpected operation"}))

		queries += 1

except:
	exit()
