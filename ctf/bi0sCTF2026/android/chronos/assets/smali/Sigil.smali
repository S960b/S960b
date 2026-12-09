.class final Lcom/example/chronos/Sigil;
.super Ljava/lang/Object;
.source "Sigil.java"


# static fields
.field static final INK:[B

.field static final MARK:[B

.field static final SEAL:[B


# direct methods
.method static constructor <clinit>()V
    .registers 1

    .line 9
    const-string v0, "julius-novachrono-grimoire-seal"

    invoke-virtual {v0}, Ljava/lang/String;->getBytes()[B

    move-result-object v0

    sput-object v0, Lcom/example/chronos/Sigil;->INK:[B

    .line 10
    const-string v0, "chronos/grimoire/v1"

    invoke-virtual {v0}, Ljava/lang/String;->getBytes()[B

    move-result-object v0

    sput-object v0, Lcom/example/chronos/Sigil;->MARK:[B

    .line 11
    const-string v0, "CHRONOS1"

    invoke-virtual {v0}, Ljava/lang/String;->getBytes()[B

    move-result-object v0

    sput-object v0, Lcom/example/chronos/Sigil;->SEAL:[B

    return-void
.end method

.method private constructor <init>()V
    .registers 1

    .line 13
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    return-void
.end method

.method static bind([B[B)[B
    .registers 5
    .param p0, "k"    # [B
    .param p1, "m"    # [B
    .annotation system Ldalvik/annotation/Throws;
        value = {
            Ljava/lang/Exception;
        }
    .end annotation

    .line 16
    const-string v0, "HmacSHA256"

    invoke-static {v0}, Ljavax/crypto/Mac;->getInstance(Ljava/lang/String;)Ljavax/crypto/Mac;

    move-result-object v1

    .line 17
    .local v1, "mac":Ljavax/crypto/Mac;
    new-instance v2, Ljavax/crypto/spec/SecretKeySpec;

    invoke-direct {v2, p0, v0}, Ljavax/crypto/spec/SecretKeySpec;-><init>([BLjava/lang/String;)V

    invoke-virtual {v1, v2}, Ljavax/crypto/Mac;->init(Ljava/security/Key;)V

    .line 18
    invoke-virtual {v1, p1}, Ljavax/crypto/Mac;->doFinal([B)[B

    move-result-object v0

    return-object v0
.end method

.method static decode(Ljava/lang/String;)[B
    .registers 6
    .param p0, "s"    # Ljava/lang/String;

    .line 48
    invoke-virtual {p0}, Ljava/lang/String;->length()I

    move-result v0

    div-int/lit8 v0, v0, 0x2

    new-array v0, v0, [B

    .line 49
    .local v0, "b":[B
    const/4 v1, 0x0

    .local v1, "i":I
    :goto_9
    array-length v2, v0

    if-ge v1, v2, :cond_2d

    .line 50
    mul-int/lit8 v2, v1, 0x2

    invoke-virtual {p0, v2}, Ljava/lang/String;->charAt(I)C

    move-result v2

    const/16 v3, 0x10

    invoke-static {v2, v3}, Ljava/lang/Character;->digit(CI)I

    move-result v2

    shl-int/lit8 v2, v2, 0x4

    mul-int/lit8 v4, v1, 0x2

    add-int/lit8 v4, v4, 0x1

    .line 51
    invoke-virtual {p0, v4}, Ljava/lang/String;->charAt(I)C

    move-result v4

    invoke-static {v4, v3}, Ljava/lang/Character;->digit(CI)I

    move-result v3

    or-int/2addr v2, v3

    int-to-byte v2, v2

    aput-byte v2, v0, v1

    .line 49
    add-int/lit8 v1, v1, 0x1

    goto :goto_9

    .line 53
    .end local v1    # "i":I
    :cond_2d
    return-object v0
.end method

.method static open([B[B[B)[B
    .registers 9
    .param p0, "k"    # [B
    .param p1, "blob"    # [B
    .param p2, "aad"    # [B
    .annotation system Ldalvik/annotation/Throws;
        value = {
            Ljava/lang/Exception;
        }
    .end annotation

    .line 40
    const-string v0, "AES/GCM/NoPadding"

    invoke-static {v0}, Ljavax/crypto/Cipher;->getInstance(Ljava/lang/String;)Ljavax/crypto/Cipher;

    move-result-object v0

    .line 41
    .local v0, "c":Ljavax/crypto/Cipher;
    new-instance v1, Ljavax/crypto/spec/SecretKeySpec;

    const-string v2, "AES"

    invoke-direct {v1, p0, v2}, Ljavax/crypto/spec/SecretKeySpec;-><init>([BLjava/lang/String;)V

    new-instance v2, Ljavax/crypto/spec/GCMParameterSpec;

    const/16 v3, 0x80

    const/4 v4, 0x0

    const/16 v5, 0xc

    invoke-direct {v2, v3, p1, v4, v5}, Ljavax/crypto/spec/GCMParameterSpec;-><init>(I[BII)V

    const/4 v3, 0x2

    invoke-virtual {v0, v3, v1, v2}, Ljavax/crypto/Cipher;->init(ILjava/security/Key;Ljava/security/spec/AlgorithmParameterSpec;)V

    .line 43
    invoke-virtual {v0, p2}, Ljavax/crypto/Cipher;->updateAAD([B)V

    .line 44
    array-length v1, p1

    sub-int/2addr v1, v5

    invoke-virtual {v0, p1, v5, v1}, Ljavax/crypto/Cipher;->doFinal([BII)[B

    move-result-object v1

    return-object v1
.end method

.method static stretch([B[B[BI)[B
    .registers 13
    .param p0, "ikm"    # [B
    .param p1, "salt"    # [B
    .param p2, "label"    # [B
    .param p3, "n"    # I
    .annotation system Ldalvik/annotation/Throws;
        value = {
            Ljava/lang/Exception;
        }
    .end annotation

    .line 22
    invoke-static {p1, p0}, Lcom/example/chronos/Sigil;->bind([B[B)[B

    move-result-object v0

    .line 23
    .local v0, "prk":[B
    new-array v1, p3, [B

    .line 24
    .local v1, "out":[B
    const/4 v2, 0x0

    new-array v3, v2, [B

    .line 25
    .local v3, "prev":[B
    const/4 v4, 0x0

    .local v4, "i":I
    const/4 v5, 0x0

    .local v5, "off":I
    :goto_b
    if-ge v5, p3, :cond_39

    .line 26
    const-string v6, "HmacSHA256"

    invoke-static {v6}, Ljavax/crypto/Mac;->getInstance(Ljava/lang/String;)Ljavax/crypto/Mac;

    move-result-object v7

    .line 27
    .local v7, "mac":Ljavax/crypto/Mac;
    new-instance v8, Ljavax/crypto/spec/SecretKeySpec;

    invoke-direct {v8, v0, v6}, Ljavax/crypto/spec/SecretKeySpec;-><init>([BLjava/lang/String;)V

    invoke-virtual {v7, v8}, Ljavax/crypto/Mac;->init(Ljava/security/Key;)V

    .line 28
    invoke-virtual {v7, v3}, Ljavax/crypto/Mac;->update([B)V

    .line 29
    invoke-virtual {v7, p2}, Ljavax/crypto/Mac;->update([B)V

    .line 30
    add-int/lit8 v6, v4, 0x1

    int-to-byte v6, v6

    invoke-virtual {v7, v6}, Ljavax/crypto/Mac;->update(B)V

    .line 31
    invoke-virtual {v7}, Ljavax/crypto/Mac;->doFinal()[B

    move-result-object v3

    .line 32
    array-length v6, v3

    sub-int v8, p3, v5

    invoke-static {v6, v8}, Ljava/lang/Math;->min(II)I

    move-result v6

    .line 33
    .local v6, "take":I
    invoke-static {v3, v2, v1, v5, v6}, Ljava/lang/System;->arraycopy(Ljava/lang/Object;ILjava/lang/Object;II)V

    .line 34
    add-int/2addr v5, v6

    .line 25
    .end local v6    # "take":I
    .end local v7    # "mac":Ljavax/crypto/Mac;
    add-int/lit8 v4, v4, 0x1

    goto :goto_b

    .line 36
    .end local v4    # "i":I
    .end local v5    # "off":I
    :cond_39
    return-object v1
.end method
