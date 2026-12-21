// Real Mario solver for the 51,712-byte Mario.exe (.NET WinForms + 16-bit DOS stub).
// Loads the assembly via reflection, unlocks the warp and replays the state chain for
// WARP STAGE 1 (level 37) and WARP STAGE 2 (level 11) to get the 32-hex DOS TOKEN.
//
// Build (Windows, 32-bit .NET Framework csc.exe):
//   C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe /nologo /platform:x86 /out:RealMarioSolver.exe scripts/03_real_mario_solver.cs
// Usage:
//   RealMarioSolver.exe assets\Mario.exe 3
// Modes: 0 = unlock + WARP0 + CLR1; 1 = verify the coin order seal;
//        2 = stop at STAGE 2 init; 3 = full run through STAGE 2 and print DOS TOKEN.
// Needs: assets/Mario.exe (included in this folder as assets/Mario.exe, 51,712 bytes).
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Reflection;
using System.Text;
using System.Security.Cryptography;

class Program
{
    static Type t, ts;
    static object obj;
    static Dictionary<int, FieldInfo> IF = new Dictionary<int, FieldInfo>();
    static Dictionary<int, FieldInfo> SF = new Dictionary<int, FieldInfo>();
    static Dictionary<int, MethodInfo> IM = new Dictionary<int, MethodInfo>();
    const BindingFlags BF = BindingFlags.Instance | BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly;

    static int Tok(MemberInfo m) { return m.MetadataToken & 0xFFFFFF; }
    static object GF(int rid) { return IF[rid].GetValue(obj); }
    static void SFset(int rid, object v) { IF[rid].SetValue(obj, v); }
    static object SFld(int rid) { return SF[rid].GetValue(null); }
    static object CM(int rid, params object[] args) { return IM[rid].Invoke(obj, args); }
    static object CS(int rid, params object[] args) { return IM[rid].Invoke(null, args); }
    static string Hex(byte[] b) { if (b == null) return "<null>"; return BitConverter.ToString(b).Replace("-", "").ToLowerInvariant(); }

    static byte[] Sha(byte[] d) { using (var h = SHA256.Create()) return h.ComputeHash(d); }
    static byte[] Cat(params byte[][] parts)
    {
        int n = 0; foreach (var p in parts) if (p != null) n += p.Length;
        var r = new byte[n]; int o = 0;
        foreach (var p in parts) if (p != null) { Buffer.BlockCopy(p, 0, r, o, p.Length); o += p.Length; }
        return r;
    }

    static void Main(string[] args)
    {
        string path = args[0];
        int mode = args.Length > 1 ? int.Parse(args[1]) : 0;
        var asm = Assembly.LoadFrom(path);
        t = asm.GetType("_x83b0fe._x3cd509");
        ts = asm.GetType("_x83b0fe._x875b1c");
        foreach (var f in t.GetFields(BF)) IF[Tok(f)] = f;
        foreach (var f in ts.GetFields(BF)) SF[Tok(f)] = f;
        foreach (var m in t.GetMethods(BF)) IM[Tok(m)] = m;
        var ctor = t.GetConstructors(BF)[0];
        obj = ctor.Invoke(new object[] { new string[0] });

        bool ok = (bool)CM(14, "a9f597a8c6860148b74406034b152096", "a9fd0a7f8b5304fc");
        Console.WriteLine("MD14=" + ok);
        Console.WriteLine("F74=" + GF(74) + " F75=" + GF(75) + " F76=" + GF(76) + " F94=" + GF(94));
        Console.WriteLine("F99unlock=" + Hex((byte[])GF(99)));

        byte[] h12 = (byte[])CS(12);
        Console.WriteLine("h12=" + Hex(h12));
        byte[] map23 = (byte[])CS(22, 23);
        byte[] map36 = (byte[])CS(22, 36);
        Console.WriteLine("map23.len=" + map23.Length + " map36.len=" + map36.Length);

        // WARP0 chain
        var sw = Stopwatch.StartNew();
        uint u13 = (uint)CS(13, sw);
        Console.WriteLine("u13=" + u13);
        string warp0 = (string)CS(8, SFld(125));
        object r18 = CM(18, warp0, (int)GF(74), (int)GF(77), (int)GF(78), (int)GF(79), (bool)GF(94) ? 1 : 0, null, h12, u13, map23);
        byte[] f99w = (byte[])GF(99);
        Console.WriteLine("F99warp0=" + Hex(f99w));

        // enter warp stage 1
        SFset(75, 1); SFset(74, 37); SFset(52, false);
        CM(15); CM(25); CM(30, true);
        Console.WriteLine("loaded level " + GF(74) + " map=" + (((byte[][])SFld(129))[36]).Length);

        // coin order
        int[][] coins = new int[][] {
            new int[]{21,8}, new int[]{22,8}, new int[]{23,8},
            new int[]{38,7}, new int[]{39,7}, new int[]{40,7},
            new int[]{54,7}, new int[]{55,7}, new int[]{56,7}
        };

        if (mode == 0 || mode == 2 || mode == 3)
        {
            foreach (var c in coins) CM(19, c[0], c[1]);
            Console.WriteLine("F101=" + GF(101) + " F102=" + GF(102) + " F103=" + GF(103));
            byte[] f100 = (byte[])GF(100);
            Console.WriteLine("F100=" + Hex(f100));
            SFset(105, 255); SFset(57, 9);
            SFset(108, true); SFset(106, 13); SFset(107, 9); SFset(52, true);

            var sw2 = Stopwatch.StartNew();
            uint u13b = (uint)CS(13, sw2);
            int combo = ((int)GF(84)) ^ (((int)GF(85)) << 8);
            CM(18, (string)CS(8, SFld(126)), 1, 37, 255, 9, combo, f100, h12, u13b, map36);
            byte[] f99c = (byte[])GF(99);
            Console.WriteLine("F99clr1=" + Hex(f99c));
            byte[] d123 = (byte[])CS(7, SFld(123));
            byte[] d124 = (byte[])CS(7, SFld(124));
            byte[] payload = (byte[])CS(11, SFld(120), d123, d124, f99c);
            Console.WriteLine("payload=" + Hex(payload));
            if ((mode == 2 || mode == 3) && payload != null && payload[0] == 88)
            {
                SFset(81, (int)payload[1]);
                SFset(88, (int)payload[2]);
                SFset(95, payload[3] != 0);
                byte[] f97 = (byte[])GF(97);
                Buffer.BlockCopy(payload, 4, f97, 0, 16);
                SFset(89, (int)payload[20]);
                SFset(90, (int)payload[21]);
                SFset(91, (int)payload[22]);
                SFset(92, (int)payload[23]);
                SFset(93, (int)payload[24]);
                byte[] f99clr = (byte[])GF(99);
                SFset(99, Sha(Cat(f99clr, f97)));
                SFset(75, 2); SFset(74, (int)GF(81)); SFset(52, false);
                CM(15); CM(25); CM(30, true);
                Console.WriteLine("STAGE2 level=" + GF(74) + " F88=" + GF(88) + " F89=" + GF(89) + " F90=" + GF(90) + " F91=" + GF(91) + " F92=" + GF(92) + " F93=" + GF(93) + " reqBig2=" + GF(95));
                Console.WriteLine("F99s2init=" + Hex((byte[])GF(99)));
                int[] ecols = (int[])CS(23, 10);
                Console.WriteLine("enemy cols(" + ecols.Length + ")=" + string.Join(",", new List<int>(ecols).ConvertAll(x => x.ToString()).ToArray()));
                for (int r = 0; r < 15; r++)
                {
                    var sb = new StringBuilder();
                    for (int col = 0; col < 145; col++)
                    {
                        int tl = Convert.ToInt32(CM(32, col, r));
                        int ch = tl;
                        sb.Append((char)ch);
                    }
                    Console.WriteLine(r.ToString("00") + " " + sb.ToString());
                }
                if (mode == 3)
                {
                    int[][] c2 = new int[][] {
                        new int[]{92,6}, new int[]{93,6}, new int[]{94,6}, new int[]{95,6}, new int[]{96,6}, new int[]{97,6}, new int[]{98,6},
                        new int[]{111,7}, new int[]{112,7}, new int[]{113,7}, new int[]{114,7}
                    };
                    foreach (var c in c2) CM(19, c[0], c[1]);
                    Console.WriteLine("S2 F101=" + GF(101) + " F102=" + GF(102) + " F103=" + GF(103));
                    Console.WriteLine("S2 F100=" + Hex((byte[])GF(100)));
                    SFset(105, 255); SFset(57, 11);
                    SFset(108, true); SFset(106, 26); SFset(107, 7); SFset(52, true);
                    var sw3 = Stopwatch.StartNew();
                    uint u13c = (uint)CS(13, sw3); Console.WriteLine("u13c=" + u13c);
                    int combo2 = ((int)GF(90)) ^ (((int)GF(91)) << 8);
                    byte[] map10 = (byte[])CS(22, (int)GF(74) - 1);
                    CM(18, (string)CS(8, SFld(127)), (int)GF(75), (int)GF(74), (int)GF(105), (int)GF(102), combo2, (byte[])GF(100), h12, u13c, map10);
                    byte[] f99fin = (byte[])GF(99);
                    Console.WriteLine("F99final=" + Hex(f99fin));
                    byte[] tok = Sha(Cat((byte[])GF(98), f99fin));
                    Console.WriteLine("TOKEN_FULL=" + Hex(tok));
                    Console.WriteLine("DOS TOKEN: " + Hex(tok).Substring(0, 32));
                }
            }
        }
        else if (mode == 1)
        {
            // verify seal check for natural order using pure crypto
            byte[] blob = (byte[])SFld(120);
            byte[] iv = new byte[16]; Buffer.BlockCopy(blob, 0, iv, 0, 16);
            byte[] ciph = new byte[32]; Buffer.BlockCopy(blob, 16, ciph, 0, 32);
            byte[] tag = new byte[16]; Buffer.BlockCopy(blob, 48, tag, 0, 16);
            byte[] encB = (byte[])CS(7, SFld(123));
            byte[] macB = (byte[])CS(7, SFld(124));
            Console.WriteLine("encB=" + Encoding.ASCII.GetString(encB) + " macB=" + Encoding.ASCII.GetString(macB));

            // brute force permutations
            string clr1 = (string)CS(8, SFld(126)); byte[] clr1b = Encoding.ASCII.GetBytes(clr1); byte[] b1=BitConverter.GetBytes(1), b37=BitConverter.GetBytes(37), b255=BitConverter.GetBytes(255), b9=BitConverter.GetBytes(9), b56=BitConverter.GetBytes(56), b0=BitConverter.GetBytes((uint)0); byte[] data48=new byte[48]; Buffer.BlockCopy(blob,0,data48,0,48); var arr = Perm(coins);
            int count = 0;
            byte[] hit = null; int[][] hitOrder = null;
            foreach (var ord in arr)
            {
                byte[] h100 = new byte[32];
                foreach (var c in ord)
                {
                    byte[] bb = new byte[45];
                    Buffer.BlockCopy(h100, 0, bb, 0, 32);
                    bb[32] = 67;
                    Buffer.BlockCopy(BitConverter.GetBytes(c[0]), 0, bb, 33, 4);
                    Buffer.BlockCopy(BitConverter.GetBytes(c[1]), 0, bb, 37, 4);
                    Buffer.BlockCopy(BitConverter.GetBytes(37), 0, bb, 41, 4);
                    h100 = Sha(bb);
                }
                byte[] buf = Cat(f99w, clr1b, b1, b37, b255, b9, b56, h100, h12, b0, map36);
                byte[] f99 = Sha(buf);
                byte[] keyMac = Sha(Cat(macB, f99));
                using (var hm = new HMACSHA256(keyMac))
                {
                    byte[] mac = hm.ComputeHash(data48);
                    bool okm = true;
                    for (int i = 0; i < 16; i++) if (mac[i] != tag[i]) { okm = false; break; }
                    if (okm) { hit = f99; hitOrder = ord; break; }
                }
                count++;
                if (count % 50000 == 0) Console.WriteLine("tested " + count);
            }
            Console.WriteLine("tested total=" + count + " hit=" + (hit != null));
            if (hit != null)
            {
                var sb = new StringBuilder(); foreach (var pr in hitOrder) { if (sb.Length > 0) sb.Append(", "); sb.Append("(" + pr[0] + "," + pr[1] + ")"); } Console.WriteLine("ORDER=" + sb.ToString());
                Console.WriteLine("F99hit=" + Hex(hit));
            }
        }
    }

    static List<int[][]> Perm(int[][] items)
    {
        var res = new List<int[][]>();
        PermRec(items, new bool[items.Length], new List<int[]>(), res);
        return res;
    }
    static void PermRec(int[][] items, bool[] used, List<int[]> cur, List<int[][]> res)
    {
        if (cur.Count == items.Length) { res.Add(cur.ToArray()); return; }
        for (int i = 0; i < items.Length; i++)
        {
            if (used[i]) continue;
            used[i] = true; cur.Add(items[i]);
            PermRec(items, used, cur, res);
            cur.RemoveAt(cur.Count - 1); used[i] = false;
        }
    }
}












