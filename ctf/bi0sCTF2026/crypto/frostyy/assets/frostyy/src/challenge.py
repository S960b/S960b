import json
import secrets

from frost2 import FROST2

frost = FROST2(n=4, threshold=3)
honest = secrets.SystemRandom().sample(range(1, 5), 2)
corrupt = [i for i in range(1, 5) if i not in honest]
h0, h1 = honest
c0, c1 = corrupt

message = secrets.token_bytes(20)
signers = tuple(sorted((h0, h1, c0)))

flag = "bi0sCTF{REDACTED}"

issued = {i: set() for i in honest}
ppo_used = set()
signing_request = None
signing_used = False

print("Public key:", hex(frost.public_key))
print("Message:", message.hex())
print("Honest parties:", honest)
print("Compromised parties:", corrupt)
print("Your shares:")

for i in corrupt:
    print(f"x_{i} = {hex(frost._shares[i])}")

print("Signing request set:", signers)

while True:
    print("\n1. PPO\n2. PSignO\n3. Submit signature\n4. Quit")
    choice = input("> ").strip()

    if choice == "4":
        break

    elif choice == "1":
        party = int(input("Honest party ID: "))
        if party not in issued or party in ppo_used:
            print("PPO unavailable for that party.")
            continue

        token = frost.PPO(party)
        issued[party].add(token)
        ppo_used.add(party)
        print("Token:", [hex(token[0]), hex(token[1])])

    elif choice == "2":
        if signing_used:
            print("PSignO already used.")
            continue

        print("Enter the token map for", signers)
        raw = json.loads(input("JSON: "))
        tokens = {int(i): (int(pair[0], 16), int(pair[1], 16))
                  for i, pair in raw.items()}
        request = frost.make_request(message, signers, tokens)

        partial = frost.PSignO(h0, request)
        signing_used = True
        if partial is None:
            print("Request rejected.")
            continue

        R, z = partial
        print(f"Partial signature: R={hex(R)}, z={hex(z)}")

        S2 = {h0}
        S3 = {i for i in honest if i in signers and request["tokens"][i] in issued[i]}
        signing_request = (request["message"], S2, S3)

    elif choice == "3":
        R = int(input("R (hex): "), 16)
        z = int(input("z (hex): "), 16)
        signature = (R, z)

        if not frost.verify(message, signature):
            print("Invalid signature.")
            continue

        h = frost.threshold - len(corrupt)
        trivial = False
        if signing_request is not None:
            old_message, S2, S3 = signing_request
            trivial = old_message == message and len(S2) >= h and S2 == S3

        if trivial:
            print("Valid signature, but trivial")
        else:
            print(flag)
            break

    else:
        print("Invalid option")
