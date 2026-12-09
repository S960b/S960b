import hashlib
import secrets


class FROST2:
    MODULUS = int("FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD129024E088A67CC74020BBEA63B139B22514A08798E3404DDEF9519B3CD3A431B302B0A6DF25F14374FE1356D6D51C245E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7EDEE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3DC2007CB8A163BF0598DA48361C55D39A69163FA8FD24CF5F83655D23DCA3AD961C62F356208552BB9ED529077096966D670C354E4ABC9804F1746C08CA18217C32905E462E36CE3BE39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9DE2BCBF6955817183995497CEA956AE515D2261898FA051015728E5A8AAAC42DAD33170D04507A33A85521ABDF1CBA64ECFB850458DBEF0A8AEA71575D060C7DB3970F85A6E1E4C7ABF5AE8CDB0933D71E8C94E04A25619DCEE3D2261AD2EE6BF12FFA06D98A0864D87602733EC86A64521F2B18177B200CBBE117577A615D6C770988C0BAD946E208E24FA074E5AB3143DB5BFCE0FD108E4B82D120A93AD2CAFFFFFFFFFFFFFFFF", 16)
    ORDER = (MODULUS - 1) // 2
    GENERATOR = 2
    ELEMENT_BYTES = (MODULUS.bit_length() + 7) // 8
    SCALAR_BYTES = (ORDER.bit_length() + 7) // 8

    def __init__(self, n, threshold):
        if (type(n) is not int or type(threshold) is not int
                or not (1 <= threshold <= n < self.ORDER)):
            raise ValueError("invalid party count or threshold")

        self.n = n
        self.threshold = threshold

        # Trusted-dealer Shamir key generation: sk_i=f(i), vk_i=g^sk_i.
        self._coefficients = [secrets.randbelow(self.ORDER) for _ in range(threshold)]
        self._shares = {
            i: sum(a * pow(i, j, self.ORDER) for j, a in enumerate(self._coefficients)) % self.ORDER
            for i in range(1, n + 1)
        }
        self.public_key = pow(self.GENERATOR, self._coefficients[0], self.MODULUS)
        self.verification_shares = {
            i: pow(self.GENERATOR, share, self.MODULUS)
            for i, share in self._shares.items()
        }

        # Active mapPP entries and a history set to prevent reissuing a nonce.
        self._nonce_store = {i: {} for i in range(1, n + 1)}
        self._issued_tokens = {i: set() for i in range(1, n + 1)}

    def _is_element(self, value):
        return (type(value) is int and 1 <= value < self.MODULUS
                and pow(value, self.ORDER, self.MODULUS) == 1)

    def PPO(self, party):
        if type(party) is not int or party not in self._nonce_store:
            raise ValueError("unknown party")

        while True:
            r = secrets.randbelow(self.ORDER)
            s = secrets.randbelow(self.ORDER)
            pp = (pow(self.GENERATOR, r, self.MODULUS), pow(self.GENERATOR, s, self.MODULUS))

            if pp not in self._issued_tokens[party]:
                self._issued_tokens[party].add(pp)
                self._nonce_store[party][pp] = (r, s)
                return pp

    def make_request(self, message, signers, tokens):
        if not isinstance(message, bytes):
            raise TypeError("message must be bytes")

        signers = tuple(sorted(signers))
        if (len(set(signers)) != len(signers) or any(type(i) is not int or i not in self._shares for i in signers)):
            raise ValueError("invalid signer set")

        if set(tokens) != set(signers):
            raise ValueError("request needs one token per signer")

        token_map = {}
        for i in signers:
            pp = tuple(tokens[i])
            if len(pp) != 2 or not all(self._is_element(x) for x in pp):
                raise ValueError("invalid nonce commitment")
            token_map[i] = pp

        return {"message": message, "signers": signers, "tokens": token_map}

    def _request_bytes(self, request):
        message = request["message"]
        signers = request["signers"]
        out = len(message).to_bytes(8, "big") + message
        out += len(signers).to_bytes(8, "big")
        for i in signers:
            out += i.to_bytes(self.SCALAR_BYTES, "big")
            out += b"".join(x.to_bytes(self.ELEMENT_BYTES, "big") for x in request["tokens"][i])
        return out

    def _hash_to_scalar(self, domain, *parts):
        data = domain + b"".join(len(x).to_bytes(8, "big") + x for x in parts)
        wide = hashlib.shake_256(data).digest(2 * self.SCALAR_BYTES)
        return int.from_bytes(wide, "big") % self.ORDER

    def _signing_parameters(self, request):
        vk = self.public_key.to_bytes(self.ELEMENT_BYTES, "big")
        d = self._hash_to_scalar(b"FROST2-H1-v1", vk, self._request_bytes(request))

        R = 1
        for i in request["signers"]:
            R_i, S_i = request["tokens"][i]
            R = R * R_i * pow(S_i, d, self.MODULUS) % self.MODULUS

        c = self._hash_to_scalar(b"FROST2-H2-v1", vk, request["message"],R.to_bytes(self.ELEMENT_BYTES, "big"),)
        return d, R, c

    def _lagrange(self, party, signers):
        if party not in signers:
            raise ValueError("party is not in signer set")
        numerator = denominator = 1
        for j in signers:
            if j != party:
                numerator = numerator * j % self.ORDER
                denominator = denominator * (j - party) % self.ORDER
        return numerator * pow(denominator, -1, self.ORDER) % self.ORDER

    def PSignO(self, party, request):
        try:
            if type(party) is not int:
                return None
            
            request = self.make_request(request["message"], request["signers"], request["tokens"])
            
            if party not in request["signers"]:
                return None

            pp = request["tokens"][party]
            nonce = self._nonce_store[party].pop(pp, None)
            if nonce is None:
                return None

            d,R,c = self._signing_parameters(request)
            r,s = nonce
            lam = self._lagrange(party, request["signers"])
            z_i = (r + d*s + c*lam*self._shares[party]) % self.ORDER
            return R, z_i
        
        except (KeyError, TypeError, ValueError):
            return None

    def aggregate(self, partials):
        partials = list(partials)
        if not partials:
            raise ValueError("no partial signatures")

        R = partials[0][0]
        
        if any(R_i != R for R_i, _ in partials):
            raise ValueError("partial signatures have different commitments")
        
        return R, sum(z_i for _, z_i in partials) % self.ORDER

    def sign(self, message, signers=None):
        if signers is None:
            signers = range(1, self.threshold + 1)
        
        signers = tuple(sorted(signers))
        
        if len(set(signers)) != len(signers) or len(signers) < self.threshold:
            raise ValueError("signing needs at least threshold distinct parties")
        
        request = self.make_request(message, signers, {i: self.PPO(i) for i in signers})
        partials = [self.PSignO(i, request) for i in request["signers"]]

        if any(part is None for part in partials):
            raise ValueError("a signer rejected the request")
        return self.aggregate(partials)

    def verify(self, message, signature):
        try:
            R, z = signature
            if not isinstance(message, bytes):
                return False
            if type(z) is not int or not 0 <= z < self.ORDER:
                return False
            if not self._is_element(R):
                return False

            c = self._hash_to_scalar(
                b"FROST2-H2-v1",
                self.public_key.to_bytes(self.ELEMENT_BYTES, "big"),
                message,
                R.to_bytes(self.ELEMENT_BYTES, "big"),
            )
            return pow(self.GENERATOR, z, self.MODULUS) == (
                R * pow(self.public_key, c, self.MODULUS) % self.MODULUS
            )
        except (TypeError, ValueError):
            return False
