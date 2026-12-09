.class public Lcom/example/chronos/ChronosActivity;
.super Landroid/app/Activity;
.source "ChronosActivity.java"


# instance fields
.field private board:Landroid/widget/TextView;

.field private field:Landroid/widget/EditText;


# direct methods
.method public constructor <init>()V
    .registers 1

    .line 20
    invoke-direct {p0}, Landroid/app/Activity;-><init>()V

    return-void
.end method

.method private run(Ljava/lang/String;)V
    .registers 4
    .param p1, "input"    # Ljava/lang/String;

    .line 41
    iget-object v0, p0, Lcom/example/chronos/ChronosActivity;->board:Landroid/widget/TextView;

    sget v1, Lcom/example/chronos/R$string;->casting:I

    invoke-virtual {v0, v1}, Landroid/widget/TextView;->setText(I)V

    .line 42
    new-instance v0, Ljava/lang/Thread;

    new-instance v1, Lcom/example/chronos/ChronosActivity$$ExternalSyntheticLambda0;

    invoke-direct {v1, p0, p1}, Lcom/example/chronos/ChronosActivity$$ExternalSyntheticLambda0;-><init>(Lcom/example/chronos/ChronosActivity;Ljava/lang/String;)V

    invoke-direct {v0, v1}, Ljava/lang/Thread;-><init>(Ljava/lang/Runnable;)V

    .line 52
    invoke-virtual {v0}, Ljava/lang/Thread;->start()V

    .line 53
    return-void
.end method

.method private work(Ljava/lang/String;)Ljava/lang/String;
    .registers 20
    .param p1, "input"    # Ljava/lang/String;
    .annotation system Ldalvik/annotation/Throws;
        value = {
            Ljava/lang/Exception;
        }
    .end annotation

    .line 56
    move-object/from16 v1, p0

    invoke-static {}, Lcom/chaquo/python/Python;->isStarted()Z

    move-result v0

    if-nez v0, :cond_10

    .line 57
    new-instance v0, Lcom/chaquo/python/android/AndroidPlatform;

    invoke-direct {v0, v1}, Lcom/chaquo/python/android/AndroidPlatform;-><init>(Landroid/content/Context;)V

    invoke-static {v0}, Lcom/chaquo/python/Python;->start(Lcom/chaquo/python/Python$Platform;)V

    .line 59
    :cond_10
    invoke-static {}, Lcom/chaquo/python/Python;->getInstance()Lcom/chaquo/python/Python;

    move-result-object v0

    const-string v2, "chronos_engine"

    invoke-virtual {v0, v2}, Lcom/chaquo/python/Python;->getModule(Ljava/lang/String;)Lcom/chaquo/python/PyObject;

    move-result-object v0

    const-string v2, "recover"

    filled-new-array/range {p1 .. p1}, [Ljava/lang/Object;

    move-result-object v3

    invoke-virtual {v0, v2, v3}, Lcom/chaquo/python/PyObject;->callAttr(Ljava/lang/String;[Ljava/lang/Object;)Lcom/chaquo/python/PyObject;

    move-result-object v2

    .line 60
    .local v2, "r":Lcom/chaquo/python/PyObject;
    if-eqz v2, :cond_105

    const-string v0, "None"

    invoke-virtual {v2}, Lcom/chaquo/python/PyObject;->toString()Ljava/lang/String;

    move-result-object v3

    invoke-virtual {v0, v3}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v0

    if-eqz v0, :cond_36

    move-object/from16 v16, v2

    goto/16 :goto_107

    .line 65
    :cond_36
    invoke-virtual {v2}, Lcom/chaquo/python/PyObject;->toString()Ljava/lang/String;

    move-result-object v0

    const-string v3, ":"

    invoke-virtual {v0, v3}, Ljava/lang/String;->split(Ljava/lang/String;)[Ljava/lang/String;

    move-result-object v3

    .line 66
    .local v3, "p":[Ljava/lang/String;
    const/4 v0, 0x0

    aget-object v4, v3, v0

    invoke-static {v4}, Lcom/example/chronos/Sigil;->decode(Ljava/lang/String;)[B

    move-result-object v4

    .line 67
    .local v4, "st":[B
    const/4 v5, 0x1

    aget-object v5, v3, v5

    invoke-static {v5}, Lcom/example/chronos/Sigil;->decode(Ljava/lang/String;)[B

    move-result-object v5

    .line 68
    .local v5, "ch":[B
    const/4 v6, 0x2

    aget-object v6, v3, v6

    invoke-static {v6}, Lcom/example/chronos/Sigil;->decode(Ljava/lang/String;)[B

    move-result-object v6

    .line 70
    .local v6, "sd":[B
    invoke-static {v4}, Lcom/example/chronos/NativeBridge;->deriveMaterial([B)[B

    move-result-object v7

    .line 72
    .local v7, "m":[B
    sget-object v8, Lcom/example/chronos/Sigil;->INK:[B

    invoke-static {v8, v7}, Lcom/example/chronos/Sigil;->bind([B[B)[B

    move-result-object v8

    .line 73
    .local v8, "tag":[B
    array-length v9, v7

    array-length v10, v8

    add-int/2addr v9, v10

    new-array v9, v9, [B

    .line 74
    .local v9, "joined":[B
    array-length v10, v7

    invoke-static {v7, v0, v9, v0, v10}, Ljava/lang/System;->arraycopy(Ljava/lang/Object;ILjava/lang/Object;II)V

    .line 75
    array-length v10, v7

    array-length v11, v8

    invoke-static {v8, v0, v9, v10, v11}, Ljava/lang/System;->arraycopy(Ljava/lang/Object;ILjava/lang/Object;II)V

    .line 76
    sget-object v10, Lcom/example/chronos/Sigil;->MARK:[B

    const/16 v11, 0x20

    invoke-static {v9, v5, v10, v11}, Lcom/example/chronos/Sigil;->stretch([B[B[BI)[B

    move-result-object v10

    .line 77
    .local v10, "k":[B
    const-string v11, "grimoire.enc"

    invoke-static {v1, v11}, Lcom/example/chronos/Assets;->read(Landroid/content/Context;Ljava/lang/String;)[B

    move-result-object v11

    sget-object v12, Lcom/example/chronos/Sigil;->SEAL:[B

    invoke-static {v10, v11, v12}, Lcom/example/chronos/Sigil;->open([B[B[B)[B

    move-result-object v11

    .line 79
    .local v11, "pw":[B
    new-instance v12, Ljava/io/File;

    invoke-virtual {v1}, Lcom/example/chronos/ChronosActivity;->getFilesDir()Ljava/io/File;

    move-result-object v13

    const-string v14, "grimoire.db"

    invoke-direct {v12, v13, v14}, Ljava/io/File;-><init>(Ljava/io/File;Ljava/lang/String;)V

    .line 80
    .local v12, "f":Ljava/io/File;
    invoke-static {v1, v14, v12}, Lcom/example/chronos/Assets;->copy(Landroid/content/Context;Ljava/lang/String;Ljava/io/File;)V

    .line 81
    const-string v13, "sqlcipher"

    invoke-static {v13}, Ljava/lang/System;->loadLibrary(Ljava/lang/String;)V

    .line 82
    new-instance v13, Ljava/lang/String;

    sget-object v14, Ljava/nio/charset/StandardCharsets;->UTF_8:Ljava/nio/charset/Charset;

    invoke-direct {v13, v11, v14}, Ljava/lang/String;-><init>([BLjava/nio/charset/Charset;)V

    const/4 v14, 0x0

    invoke-static {v12, v13, v14, v14, v14}, Lnet/zetetic/database/sqlcipher/SQLiteDatabase;->openOrCreateDatabase(Ljava/io/File;Ljava/lang/String;Lnet/zetetic/database/sqlcipher/SQLiteDatabase$CursorFactory;Lnet/zetetic/database/DatabaseErrorHandler;Lnet/zetetic/database/sqlcipher/SQLiteDatabaseHook;)Lnet/zetetic/database/sqlcipher/SQLiteDatabase;

    move-result-object v13

    .line 85
    .local v13, "db":Lnet/zetetic/database/sqlcipher/SQLiteDatabase;
    new-instance v14, Ljava/io/ByteArrayOutputStream;

    invoke-direct {v14}, Ljava/io/ByteArrayOutputStream;-><init>()V

    .line 86
    .local v14, "prog":Ljava/io/ByteArrayOutputStream;
    const-string v15, "SELECT glyphs FROM scrolls WHERE ward=\'arcane\' ORDER BY page"

    move-object/from16 v16, v2

    .end local v2    # "r":Lcom/chaquo/python/PyObject;
    .local v16, "r":Lcom/chaquo/python/PyObject;
    new-array v2, v0, [Ljava/lang/String;

    invoke-virtual {v13, v15, v2}, Lnet/zetetic/database/sqlcipher/SQLiteDatabase;->rawQuery(Ljava/lang/String;[Ljava/lang/String;)Landroid/database/Cursor;

    move-result-object v2

    .line 88
    .local v2, "c":Landroid/database/Cursor;
    :goto_af
    :try_start_af
    invoke-interface {v2}, Landroid/database/Cursor;->moveToNext()Z

    move-result v15

    if-eqz v15, :cond_bd

    .line 89
    invoke-interface {v2, v0}, Landroid/database/Cursor;->getBlob(I)[B

    move-result-object v15

    invoke-virtual {v14, v15}, Ljava/io/ByteArrayOutputStream;->write([B)V
    :try_end_bc
    .catchall {:try_start_af .. :try_end_bc} :catchall_f8

    goto :goto_af

    .line 91
    :cond_bd
    if-eqz v2, :cond_c2

    invoke-interface {v2}, Landroid/database/Cursor;->close()V

    .line 93
    .end local v2    # "c":Landroid/database/Cursor;
    :cond_c2
    const-string v2, "SELECT essence FROM relics WHERE id=1"

    new-array v15, v0, [Ljava/lang/String;

    invoke-virtual {v13, v2, v15}, Lnet/zetetic/database/sqlcipher/SQLiteDatabase;->rawQuery(Ljava/lang/String;[Ljava/lang/String;)Landroid/database/Cursor;

    move-result-object v2

    .line 95
    .restart local v2    # "c":Landroid/database/Cursor;
    :try_start_ca
    invoke-interface {v2}, Landroid/database/Cursor;->moveToFirst()Z

    .line 96
    invoke-interface {v2, v0}, Landroid/database/Cursor;->getBlob(I)[B

    move-result-object v0
    :try_end_d1
    .catchall {:try_start_ca .. :try_end_d1} :catchall_eb

    .line 97
    .local v0, "blob":[B
    if-eqz v2, :cond_d6

    invoke-interface {v2}, Landroid/database/Cursor;->close()V

    .line 98
    .end local v2    # "c":Landroid/database/Cursor;
    :cond_d6
    invoke-virtual {v13}, Lnet/zetetic/database/sqlcipher/SQLiteDatabase;->close()V

    .line 100
    invoke-virtual {v14}, Ljava/io/ByteArrayOutputStream;->toByteArray()[B

    move-result-object v2

    invoke-static {v6, v7, v2, v0}, Lcom/example/chronos/NativeBridge;->runVm([B[B[B[B)[B

    move-result-object v2

    .line 101
    .local v2, "out":[B
    new-instance v15, Ljava/lang/String;

    move-object/from16 v17, v0

    .end local v0    # "blob":[B
    .local v17, "blob":[B
    sget-object v0, Ljava/nio/charset/StandardCharsets;->UTF_8:Ljava/nio/charset/Charset;

    invoke-direct {v15, v2, v0}, Ljava/lang/String;-><init>([BLjava/nio/charset/Charset;)V

    return-object v15

    .line 93
    .end local v17    # "blob":[B
    .local v2, "c":Landroid/database/Cursor;
    :catchall_eb
    move-exception v0

    move-object v15, v0

    if-eqz v2, :cond_f7

    :try_start_ef
    invoke-interface {v2}, Landroid/database/Cursor;->close()V
    :try_end_f2
    .catchall {:try_start_ef .. :try_end_f2} :catchall_f3

    goto :goto_f7

    :catchall_f3
    move-exception v0

    invoke-virtual {v15, v0}, Ljava/lang/Throwable;->addSuppressed(Ljava/lang/Throwable;)V

    :cond_f7
    :goto_f7
    throw v15

    .line 86
    :catchall_f8
    move-exception v0

    move-object v15, v0

    if-eqz v2, :cond_104

    :try_start_fc
    invoke-interface {v2}, Landroid/database/Cursor;->close()V
    :try_end_ff
    .catchall {:try_start_fc .. :try_end_ff} :catchall_100

    goto :goto_104

    :catchall_100
    move-exception v0

    invoke-virtual {v15, v0}, Ljava/lang/Throwable;->addSuppressed(Ljava/lang/Throwable;)V

    :cond_104
    :goto_104
    throw v15

    .line 60
    .end local v3    # "p":[Ljava/lang/String;
    .end local v4    # "st":[B
    .end local v5    # "ch":[B
    .end local v6    # "sd":[B
    .end local v7    # "m":[B
    .end local v8    # "tag":[B
    .end local v9    # "joined":[B
    .end local v10    # "k":[B
    .end local v11    # "pw":[B
    .end local v12    # "f":Ljava/io/File;
    .end local v13    # "db":Lnet/zetetic/database/sqlcipher/SQLiteDatabase;
    .end local v14    # "prog":Ljava/io/ByteArrayOutputStream;
    .end local v16    # "r":Lcom/chaquo/python/PyObject;
    .local v2, "r":Lcom/chaquo/python/PyObject;
    :cond_105
    move-object/from16 v16, v2

    .line 61
    .end local v2    # "r":Lcom/chaquo/python/PyObject;
    .restart local v16    # "r":Lcom/chaquo/python/PyObject;
    :goto_107
    const-string v0, "grimoire"

    const-string v2, "the sequence breaks"

    invoke-static {v0, v2}, Landroid/util/Log;->d(Ljava/lang/String;Ljava/lang/String;)I

    .line 62
    sget v0, Lcom/example/chronos/R$string;->runes_rejected:I

    invoke-virtual {v1, v0}, Lcom/example/chronos/ChronosActivity;->getString(I)Ljava/lang/String;

    move-result-object v0

    return-object v0
.end method


# virtual methods
.method synthetic lambda$onCreate$0$com-example-chronos-ChronosActivity(Landroid/view/View;)V
    .registers 3
    .param p1, "v"    # Landroid/view/View;

    .line 31
    iget-object v0, p0, Lcom/example/chronos/ChronosActivity;->field:Landroid/widget/EditText;

    invoke-virtual {v0}, Landroid/widget/EditText;->getText()Landroid/text/Editable;

    move-result-object v0

    invoke-virtual {v0}, Ljava/lang/Object;->toString()Ljava/lang/String;

    move-result-object v0

    invoke-direct {p0, v0}, Lcom/example/chronos/ChronosActivity;->run(Ljava/lang/String;)V

    return-void
.end method

.method synthetic lambda$run$1$com-example-chronos-ChronosActivity(Ljava/lang/String;)V
    .registers 3
    .param p1, "shown"    # Ljava/lang/String;

    .line 51
    iget-object v0, p0, Lcom/example/chronos/ChronosActivity;->board:Landroid/widget/TextView;

    invoke-virtual {v0, p1}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V

    return-void
.end method

.method synthetic lambda$run$2$com-example-chronos-ChronosActivity(Ljava/lang/String;)V
    .registers 5
    .param p1, "input"    # Ljava/lang/String;

    .line 45
    :try_start_0
    invoke-direct {p0, p1}, Lcom/example/chronos/ChronosActivity;->work(Ljava/lang/String;)Ljava/lang/String;

    move-result-object v0
    :try_end_4
    .catch Ljava/lang/Exception; {:try_start_0 .. :try_end_4} :catch_5

    .line 49
    .local v0, "line":Ljava/lang/String;
    goto :goto_14

    .line 46
    .end local v0    # "line":Ljava/lang/String;
    :catch_5
    move-exception v0

    .line 47
    .local v0, "e":Ljava/lang/Exception;
    const-string v1, "grimoire"

    const-string v2, "the seal holds"

    invoke-static {v1, v2, v0}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I

    .line 48
    sget v1, Lcom/example/chronos/R$string;->grimoire_resists:I

    invoke-virtual {p0, v1}, Lcom/example/chronos/ChronosActivity;->getString(I)Ljava/lang/String;

    move-result-object v1

    move-object v0, v1

    .line 50
    .local v0, "line":Ljava/lang/String;
    :goto_14
    move-object v1, v0

    .line 51
    .local v1, "shown":Ljava/lang/String;
    new-instance v2, Lcom/example/chronos/ChronosActivity$$ExternalSyntheticLambda2;

    invoke-direct {v2, p0, v1}, Lcom/example/chronos/ChronosActivity$$ExternalSyntheticLambda2;-><init>(Lcom/example/chronos/ChronosActivity;Ljava/lang/String;)V

    invoke-virtual {p0, v2}, Lcom/example/chronos/ChronosActivity;->runOnUiThread(Ljava/lang/Runnable;)V

    .line 52
    return-void
.end method

.method protected onCreate(Landroid/os/Bundle;)V
    .registers 4
    .param p1, "state"    # Landroid/os/Bundle;

    .line 27
    invoke-super {p0, p1}, Landroid/app/Activity;->onCreate(Landroid/os/Bundle;)V

    .line 28
    sget v0, Lcom/example/chronos/R$layout;->activity_chronos:I

    invoke-virtual {p0, v0}, Lcom/example/chronos/ChronosActivity;->setContentView(I)V

    .line 29
    sget v0, Lcom/example/chronos/R$id;->runeInput:I

    invoke-virtual {p0, v0}, Lcom/example/chronos/ChronosActivity;->findViewById(I)Landroid/view/View;

    move-result-object v0

    check-cast v0, Landroid/widget/EditText;

    iput-object v0, p0, Lcom/example/chronos/ChronosActivity;->field:Landroid/widget/EditText;

    .line 30
    sget v0, Lcom/example/chronos/R$id;->resultText:I

    invoke-virtual {p0, v0}, Lcom/example/chronos/ChronosActivity;->findViewById(I)Landroid/view/View;

    move-result-object v0

    check-cast v0, Landroid/widget/TextView;

    iput-object v0, p0, Lcom/example/chronos/ChronosActivity;->board:Landroid/widget/TextView;

    .line 31
    sget v0, Lcom/example/chronos/R$id;->castButton:I

    invoke-virtual {p0, v0}, Lcom/example/chronos/ChronosActivity;->findViewById(I)Landroid/view/View;

    move-result-object v0

    new-instance v1, Lcom/example/chronos/ChronosActivity$$ExternalSyntheticLambda1;

    invoke-direct {v1, p0}, Lcom/example/chronos/ChronosActivity$$ExternalSyntheticLambda1;-><init>(Lcom/example/chronos/ChronosActivity;)V

    invoke-virtual {v0, v1}, Landroid/view/View;->setOnClickListener(Landroid/view/View$OnClickListener;)V

    .line 33
    invoke-virtual {p0}, Lcom/example/chronos/ChronosActivity;->getIntent()Landroid/content/Intent;

    move-result-object v0

    const-string v1, "runes"

    invoke-virtual {v0, v1}, Landroid/content/Intent;->getStringExtra(Ljava/lang/String;)Ljava/lang/String;

    move-result-object v0

    .line 34
    .local v0, "given":Ljava/lang/String;
    if-eqz v0, :cond_3e

    .line 35
    iget-object v1, p0, Lcom/example/chronos/ChronosActivity;->field:Landroid/widget/EditText;

    invoke-virtual {v1, v0}, Landroid/widget/EditText;->setText(Ljava/lang/CharSequence;)V

    .line 36
    invoke-direct {p0, v0}, Lcom/example/chronos/ChronosActivity;->run(Ljava/lang/String;)V

    .line 38
    :cond_3e
    return-void
.end method
