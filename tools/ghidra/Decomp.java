

import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;
import java.io.*;
public class Decomp extends GhidraScript {
    public void run() throws Exception {
        String[] a = getScriptArgs();
        DecompInterface di = new DecompInterface(); di.openProgram(currentProgram);
        try (PrintWriter w = new PrintWriter(new FileWriter(a[0]))) {
            for (int i = 1; i < a.length; i++) {
                Function f = getFunctionContaining(toAddr(a[i]));
                if (f == null) { createFunction(toAddr(a[i]), null); f = getFunctionAt(toAddr(a[i])); }
                if (f == null) { w.println("==== " + a[i] + ": no function there"); continue; }
                DecompileResults r = di.decompileFunction(f, 60, monitor);
                w.println("==== " + a[i] + " " + f.getName() + " (entry " + f.getEntryPoint() + ")");
                w.println(r.decompileCompleted() ? r.getDecompiledFunction().getC() : "decompile failed: " + r.getErrorMessage());
            }
        }
    }
}
