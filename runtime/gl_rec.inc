

#define GLR_SYNC 0x8000u
typedef struct { GLint a0; GLint a1; GLsizei a2; GLsizei a3;  char pad_; } GLA_glViewport;
typedef struct { GLint a0; GLint a1; GLsizei a2; GLsizei a3;  char pad_; } GLA_glScissor;
typedef struct { GLenum a0;  char pad_; } GLA_glEnable;
typedef struct { GLenum a0;  char pad_; } GLA_glDisable;
typedef struct { GLbitfield a0;  char pad_; } GLA_glClear;
typedef struct { GLfloat a0; GLfloat a1; GLfloat a2; GLfloat a3;  char pad_; } GLA_glClearColor;
typedef struct { GLdouble a0;  char pad_; } GLA_glClearDepth;
typedef struct { GLboolean a0; GLboolean a1; GLboolean a2; GLboolean a3;  char pad_; } GLA_glColorMask;
typedef struct { GLboolean a0;  char pad_; } GLA_glDepthMask;
typedef struct { GLenum a0;  char pad_; } GLA_glDepthFunc;
typedef struct { GLenum a0; GLenum a1;  char pad_; } GLA_glBlendFunc;
typedef struct { GLenum a0;  char pad_; } GLA_glBlendEquation;
typedef struct { GLenum a0; GLenum a1; GLenum a2; GLenum a3;  char pad_; } GLA_glBlendFuncSeparate;
typedef struct { GLenum a0; GLenum a1;  char pad_; } GLA_glBlendEquationSeparate;
typedef struct { GLenum a0;  char pad_; } GLA_glCullFace;
typedef struct { GLenum a0;  char pad_; } GLA_glFrontFace;
typedef struct { GLsizei a0; GLuint * a1;  char pad_; } GLA_glGenTextures;
typedef struct { GLsizei a0; const GLuint * a1;  char pad_; } GLA_glDeleteTextures;
typedef struct { GLenum a0; GLuint a1;  char pad_; } GLA_glBindTexture;
typedef struct { GLenum a0; GLint a1; GLint a2; GLsizei a3; GLsizei a4; GLint a5; GLenum a6; GLenum a7; const void * a8;  char pad_; } GLA_glTexImage2D;
typedef struct { GLenum a0; GLenum a1; GLint a2;  char pad_; } GLA_glTexParameteri;
typedef struct { GLenum a0; GLenum a1; GLfloat a2;  char pad_; } GLA_glTexParameterf;
typedef struct { GLenum a0;  char pad_; } GLA_glGenerateMipmap;
typedef struct { GLenum a0; GLfloat * a1;  char pad_; } GLA_glGetFloatv;
typedef struct { GLenum a0; GLboolean ret; char pad_; } GLA_glIsEnabled;
typedef struct { GLenum a0;  char pad_; } GLA_glActiveTexture;
typedef struct { GLenum a0; GLint a1;  char pad_; } GLA_glPixelStorei;
typedef struct { GLint a0; GLint a1; GLsizei a2; GLsizei a3; GLenum a4; GLenum a5; void * a6;  char pad_; } GLA_glReadPixels;
typedef struct {  GLenum ret; char pad_; } GLA_glGetError;
typedef struct { GLenum a0; const GLubyte * ret; char pad_; } GLA_glGetString;
typedef struct {   char pad_; } GLA_glFinish;
typedef struct {   char pad_; } GLA_glFlush;
typedef struct { GLenum a0; GLintptr a1; GLsizeiptr a2; const void * a3;  char pad_; } GLA_glBufferSubData;
typedef struct { GLenum a0; GLintptr a1; GLsizeiptr a2; GLbitfield a3; void * ret; char pad_; } GLA_glMapBufferRange;
typedef struct { GLenum a0; GLboolean ret; char pad_; } GLA_glUnmapBuffer;
typedef struct { GLenum a0; GLsizei a1; GLenum a2; const void * a3; GLint a4;  char pad_; } GLA_glDrawElementsBaseVertex;
typedef struct { GLenum a0; GLint a1; GLenum a2; GLsizei a3; GLsizei a4; GLint a5; GLsizei a6; const void * a7;  char pad_; } GLA_glCompressedTexImage2D;
typedef struct { GLenum a0; GLuint a1; const GLubyte * ret; char pad_; } GLA_glGetStringi;
typedef struct { GLenum a0; GLint * a1;  char pad_; } GLA_glGetIntegerv;
typedef struct { GLenum a0; GLuint ret; char pad_; } GLA_glCreateShader;
typedef struct { GLuint a0; GLsizei a1; const GLchar *const * a2; const GLint * a3;  char pad_; } GLA_glShaderSource;
typedef struct { GLuint a0;  char pad_; } GLA_glCompileShader;
typedef struct { GLuint a0; GLenum a1; GLint * a2;  char pad_; } GLA_glGetShaderiv;
typedef struct { GLuint a0; GLsizei a1; GLsizei * a2; GLchar * a3;  char pad_; } GLA_glGetShaderInfoLog;
typedef struct {  GLuint ret; char pad_; } GLA_glCreateProgram;
typedef struct { GLuint a0; GLuint a1;  char pad_; } GLA_glAttachShader;
typedef struct { GLuint a0;  char pad_; } GLA_glLinkProgram;
typedef struct { GLuint a0; GLenum a1; GLint * a2;  char pad_; } GLA_glGetProgramiv;
typedef struct { GLuint a0; GLsizei a1; GLsizei * a2; GLchar * a3;  char pad_; } GLA_glGetProgramInfoLog;
typedef struct { GLuint a0;  char pad_; } GLA_glUseProgram;
typedef struct { GLuint a0; const GLchar * a1; GLint ret; char pad_; } GLA_glGetUniformLocation;
typedef struct { GLint a0; GLint a1;  char pad_; } GLA_glUniform1i;
typedef struct { GLint a0; GLsizei a1; const GLint * a2;  char pad_; } GLA_glUniform1iv;
typedef struct { GLint a0; GLsizei a1; const GLint * a2;  char pad_; } GLA_glUniform4iv;
typedef struct { GLint a0; GLfloat a1;  char pad_; } GLA_glUniform1f;
typedef struct { GLint a0; GLfloat a1; GLfloat a2;  char pad_; } GLA_glUniform2f;
typedef struct { GLint a0; GLsizei a1; const GLfloat * a2;  char pad_; } GLA_glUniform1fv;
typedef struct { GLint a0; GLsizei a1; const GLfloat * a2;  char pad_; } GLA_glUniform2fv;
typedef struct { GLint a0; GLfloat a1; GLfloat a2; GLfloat a3;  char pad_; } GLA_glUniform3f;
typedef struct { GLint a0; GLfloat a1; GLfloat a2; GLfloat a3; GLfloat a4;  char pad_; } GLA_glUniform4f;
typedef struct { GLint a0; GLint a1; GLint a2; GLint a3; GLint a4;  char pad_; } GLA_glUniform4i;
typedef struct { GLuint a0; GLuint a1; const GLchar * a2;  char pad_; } GLA_glBindAttribLocation;
typedef struct { GLsizei a0; GLuint * a1;  char pad_; } GLA_glGenVertexArrays;
typedef struct { GLuint a0;  char pad_; } GLA_glBindVertexArray;
typedef struct { GLsizei a0; GLuint * a1;  char pad_; } GLA_glGenBuffers;
typedef struct { GLenum a0; GLuint a1;  char pad_; } GLA_glBindBuffer;
typedef struct { GLenum a0; GLsizeiptr a1; const void * a2; GLenum a3;  char pad_; } GLA_glBufferData;
typedef struct { GLuint a0; GLint a1; GLenum a2; GLboolean a3; GLsizei a4; const void * a5;  char pad_; } GLA_glVertexAttribPointer;
typedef struct { GLuint a0;  char pad_; } GLA_glEnableVertexAttribArray;
typedef struct { GLenum a0; GLint a1; GLsizei a2;  char pad_; } GLA_glDrawArrays;
typedef struct { GLenum a0; GLsizei a1; GLenum a2; const void * a3;  char pad_; } GLA_glDrawElements;
typedef struct { GLenum a0; GLenum a1; GLuint a2;  char pad_; } GLA_glTexBuffer;
typedef struct { GLsizei a0; GLuint * a1;  char pad_; } GLA_glGenQueries;
typedef struct { GLenum a0; GLuint a1;  char pad_; } GLA_glBeginQuery;
typedef struct { GLenum a0;  char pad_; } GLA_glEndQuery;
typedef struct { GLuint a0; GLenum a1;  char pad_; } GLA_glQueryCounter;
typedef struct { GLuint a0; GLenum a1; GLint * a2;  char pad_; } GLA_glGetQueryObjectiv;
typedef struct { GLuint a0; GLenum a1; unsigned long long * a2;  char pad_; } GLA_glGetQueryObjectui64v;
typedef struct { GLuint a0; GLint a1; GLenum a2; GLsizei a3; const void * a4;  char pad_; } GLA_glVertexAttribIPointer;
typedef struct { GLuint a0; GLuint a1;  char pad_; } GLA_glVertexAttribI1ui;
typedef struct { GLsizei a0; GLuint * a1;  char pad_; } GLA_glGenFramebuffers;
typedef struct { GLsizei a0; const GLuint * a1;  char pad_; } GLA_glDeleteFramebuffers;
typedef struct { GLenum a0; GLuint a1;  char pad_; } GLA_glBindFramebuffer;
typedef struct { GLenum a0; GLenum a1; GLenum a2; GLuint a3; GLint a4;  char pad_; } GLA_glFramebufferTexture2D;
typedef struct { GLsizei a0; GLuint * a1;  char pad_; } GLA_glGenRenderbuffers;
typedef struct { GLenum a0; GLuint a1;  char pad_; } GLA_glBindRenderbuffer;
typedef struct { GLenum a0; GLenum a1; GLsizei a2; GLsizei a3;  char pad_; } GLA_glRenderbufferStorage;
typedef struct { GLenum a0; GLenum a1; GLenum a2; GLuint a3;  char pad_; } GLA_glFramebufferRenderbuffer;
typedef struct { GLenum a0; GLenum ret; char pad_; } GLA_glCheckFramebufferStatus;
typedef struct { GLint a0; GLint a1; GLint a2; GLint a3; GLint a4; GLint a5; GLint a6; GLint a7; GLbitfield a8; GLenum a9;  char pad_; } GLA_glBlitFramebuffer;
typedef struct { GLenum a0; GLbitfield a1; GLsync ret; char pad_; } GLA_glFenceSync;
typedef struct { GLsync a0; GLbitfield a1; GLuint64 a2; GLenum ret; char pad_; } GLA_glClientWaitSync;
typedef struct { GLsync a0;  char pad_; } GLA_glDeleteSync;
typedef struct { GLuint a0;  char pad_; } GLA_glDeleteProgram;
typedef struct { GLuint a0;  char pad_; } GLA_glDeleteShader;
typedef struct { GLuint a0; GLuint a1;  char pad_; } GLA_glDetachShader;
typedef struct { GLsizei a0; const GLuint * a1;  char pad_; } GLA_glDeleteBuffers;
typedef struct { GLuint a0; GLsizei a1; GLsizei * a2; GLenum * a3; void * a4;  char pad_; } GLA_glGetProgramBinary;
typedef struct { GLuint a0; GLenum a1; const void * a2; GLsizei a3;  char pad_; } GLA_glProgramBinary;
typedef struct { GLuint a0; GLenum a1; GLint a2;  char pad_; } GLA_glProgramParameteri;
typedef struct { GLuint a0;  char pad_; } GLA_glMaxShaderCompilerThreadsKHR;
typedef struct { GLuint a0;  char pad_; } GLA_glMaxShaderCompilerThreadsARB;
typedef struct { GLenum a0; GLsizeiptr a1; const void * a2; GLbitfield a3;  char pad_; } GLA_glBufferStorage;
typedef struct { GLuint a0; GLsizei a1; const GLuint * a2;  char pad_; } GLA_glBindTextures;
typedef struct { GLenum a0;  char pad_; } GLA_glLogicOp;
typedef struct { GLuint a0; GLuint a1;  char pad_; } GLA_glVertexAttribDivisor;
typedef struct { GLenum a0; GLenum a1; const void * a2; GLsizei a3; GLsizei a4;  char pad_; } GLA_glMultiDrawElementsIndirect;
static void glr_run(unsigned id, void *p) {
    switch (id) {
    case GLI_glViewport: { GLA_glViewport *q = (GLA_glViewport *)p; fn_glViewport(q->a0, q->a1, q->a2, q->a3); break; }
    case GLI_glScissor: { GLA_glScissor *q = (GLA_glScissor *)p; fn_glScissor(q->a0, q->a1, q->a2, q->a3); break; }
    case GLI_glEnable: { GLA_glEnable *q = (GLA_glEnable *)p; fn_glEnable(q->a0); break; }
    case GLI_glDisable: { GLA_glDisable *q = (GLA_glDisable *)p; fn_glDisable(q->a0); break; }
    case GLI_glClear: { GLA_glClear *q = (GLA_glClear *)p; fn_glClear(q->a0); break; }
    case GLI_glClearColor: { GLA_glClearColor *q = (GLA_glClearColor *)p; fn_glClearColor(q->a0, q->a1, q->a2, q->a3); break; }
    case GLI_glClearDepth: { GLA_glClearDepth *q = (GLA_glClearDepth *)p; fn_glClearDepth(q->a0); break; }
    case GLI_glColorMask: { GLA_glColorMask *q = (GLA_glColorMask *)p; fn_glColorMask(q->a0, q->a1, q->a2, q->a3); break; }
    case GLI_glDepthMask: { GLA_glDepthMask *q = (GLA_glDepthMask *)p; fn_glDepthMask(q->a0); break; }
    case GLI_glDepthFunc: { GLA_glDepthFunc *q = (GLA_glDepthFunc *)p; fn_glDepthFunc(q->a0); break; }
    case GLI_glBlendFunc: { GLA_glBlendFunc *q = (GLA_glBlendFunc *)p; fn_glBlendFunc(q->a0, q->a1); break; }
    case GLI_glBlendEquation: { GLA_glBlendEquation *q = (GLA_glBlendEquation *)p; fn_glBlendEquation(q->a0); break; }
    case GLI_glBlendFuncSeparate: { GLA_glBlendFuncSeparate *q = (GLA_glBlendFuncSeparate *)p; fn_glBlendFuncSeparate(q->a0, q->a1, q->a2, q->a3); break; }
    case GLI_glBlendEquationSeparate: { GLA_glBlendEquationSeparate *q = (GLA_glBlendEquationSeparate *)p; fn_glBlendEquationSeparate(q->a0, q->a1); break; }
    case GLI_glCullFace: { GLA_glCullFace *q = (GLA_glCullFace *)p; fn_glCullFace(q->a0); break; }
    case GLI_glFrontFace: { GLA_glFrontFace *q = (GLA_glFrontFace *)p; fn_glFrontFace(q->a0); break; }
    case GLI_glGenTextures: { GLA_glGenTextures *q = (GLA_glGenTextures *)p; fn_glGenTextures(q->a0, q->a1); break; }
    case GLI_glDeleteTextures: { GLA_glDeleteTextures *q = (GLA_glDeleteTextures *)p; fn_glDeleteTextures(q->a0, q->a1); break; }
    case GLI_glBindTexture: { GLA_glBindTexture *q = (GLA_glBindTexture *)p; fn_glBindTexture(q->a0, q->a1); break; }
    case GLI_glTexImage2D: { GLA_glTexImage2D *q = (GLA_glTexImage2D *)p; fn_glTexImage2D(q->a0, q->a1, q->a2, q->a3, q->a4, q->a5, q->a6, q->a7, q->a8); break; }
    case GLI_glTexParameteri: { GLA_glTexParameteri *q = (GLA_glTexParameteri *)p; fn_glTexParameteri(q->a0, q->a1, q->a2); break; }
    case GLI_glTexParameterf: { GLA_glTexParameterf *q = (GLA_glTexParameterf *)p; fn_glTexParameterf(q->a0, q->a1, q->a2); break; }
    case GLI_glGenerateMipmap: { GLA_glGenerateMipmap *q = (GLA_glGenerateMipmap *)p; fn_glGenerateMipmap(q->a0); break; }
    case GLI_glGetFloatv: { GLA_glGetFloatv *q = (GLA_glGetFloatv *)p; fn_glGetFloatv(q->a0, q->a1); break; }
    case GLI_glIsEnabled: { GLA_glIsEnabled *q = (GLA_glIsEnabled *)p; q->ret = fn_glIsEnabled(q->a0); break; }
    case GLI_glActiveTexture: { GLA_glActiveTexture *q = (GLA_glActiveTexture *)p; fn_glActiveTexture(q->a0); break; }
    case GLI_glPixelStorei: { GLA_glPixelStorei *q = (GLA_glPixelStorei *)p; fn_glPixelStorei(q->a0, q->a1); break; }
    case GLI_glReadPixels: { GLA_glReadPixels *q = (GLA_glReadPixels *)p; fn_glReadPixels(q->a0, q->a1, q->a2, q->a3, q->a4, q->a5, q->a6); break; }
    case GLI_glGetError: { GLA_glGetError *q = (GLA_glGetError *)p; q->ret = fn_glGetError(); break; }
    case GLI_glGetString: { GLA_glGetString *q = (GLA_glGetString *)p; q->ret = fn_glGetString(q->a0); break; }
    case GLI_glFinish: { GLA_glFinish *q = (GLA_glFinish *)p; fn_glFinish(); break; }
    case GLI_glFlush: { GLA_glFlush *q = (GLA_glFlush *)p; fn_glFlush(); break; }
    case GLI_glBufferSubData: { GLA_glBufferSubData *q = (GLA_glBufferSubData *)p; fn_glBufferSubData(q->a0, q->a1, q->a2, q->a3); break; }
    case GLI_glMapBufferRange: { GLA_glMapBufferRange *q = (GLA_glMapBufferRange *)p; q->ret = fn_glMapBufferRange(q->a0, q->a1, q->a2, q->a3); break; }
    case GLI_glUnmapBuffer: { GLA_glUnmapBuffer *q = (GLA_glUnmapBuffer *)p; q->ret = fn_glUnmapBuffer(q->a0); break; }
    case GLI_glDrawElementsBaseVertex: { GLA_glDrawElementsBaseVertex *q = (GLA_glDrawElementsBaseVertex *)p; fn_glDrawElementsBaseVertex(q->a0, q->a1, q->a2, q->a3, q->a4); break; }
    case GLI_glCompressedTexImage2D: { GLA_glCompressedTexImage2D *q = (GLA_glCompressedTexImage2D *)p; fn_glCompressedTexImage2D(q->a0, q->a1, q->a2, q->a3, q->a4, q->a5, q->a6, q->a7); break; }
    case GLI_glGetStringi: { GLA_glGetStringi *q = (GLA_glGetStringi *)p; q->ret = fn_glGetStringi(q->a0, q->a1); break; }
    case GLI_glGetIntegerv: { GLA_glGetIntegerv *q = (GLA_glGetIntegerv *)p; fn_glGetIntegerv(q->a0, q->a1); break; }
    case GLI_glCreateShader: { GLA_glCreateShader *q = (GLA_glCreateShader *)p; q->ret = fn_glCreateShader(q->a0); break; }
    case GLI_glShaderSource: { GLA_glShaderSource *q = (GLA_glShaderSource *)p; fn_glShaderSource(q->a0, q->a1, q->a2, q->a3); break; }
    case GLI_glCompileShader: { GLA_glCompileShader *q = (GLA_glCompileShader *)p; fn_glCompileShader(q->a0); break; }
    case GLI_glGetShaderiv: { GLA_glGetShaderiv *q = (GLA_glGetShaderiv *)p; fn_glGetShaderiv(q->a0, q->a1, q->a2); break; }
    case GLI_glGetShaderInfoLog: { GLA_glGetShaderInfoLog *q = (GLA_glGetShaderInfoLog *)p; fn_glGetShaderInfoLog(q->a0, q->a1, q->a2, q->a3); break; }
    case GLI_glCreateProgram: { GLA_glCreateProgram *q = (GLA_glCreateProgram *)p; q->ret = fn_glCreateProgram(); break; }
    case GLI_glAttachShader: { GLA_glAttachShader *q = (GLA_glAttachShader *)p; fn_glAttachShader(q->a0, q->a1); break; }
    case GLI_glLinkProgram: { GLA_glLinkProgram *q = (GLA_glLinkProgram *)p; fn_glLinkProgram(q->a0); break; }
    case GLI_glGetProgramiv: { GLA_glGetProgramiv *q = (GLA_glGetProgramiv *)p; fn_glGetProgramiv(q->a0, q->a1, q->a2); break; }
    case GLI_glGetProgramInfoLog: { GLA_glGetProgramInfoLog *q = (GLA_glGetProgramInfoLog *)p; fn_glGetProgramInfoLog(q->a0, q->a1, q->a2, q->a3); break; }
    case GLI_glUseProgram: { GLA_glUseProgram *q = (GLA_glUseProgram *)p; fn_glUseProgram(q->a0); break; }
    case GLI_glGetUniformLocation: { GLA_glGetUniformLocation *q = (GLA_glGetUniformLocation *)p; q->ret = fn_glGetUniformLocation(q->a0, q->a1); break; }
    case GLI_glUniform1i: { GLA_glUniform1i *q = (GLA_glUniform1i *)p; fn_glUniform1i(q->a0, q->a1); break; }
    case GLI_glUniform1iv: { GLA_glUniform1iv *q = (GLA_glUniform1iv *)p; fn_glUniform1iv(q->a0, q->a1, q->a2); break; }
    case GLI_glUniform4iv: { GLA_glUniform4iv *q = (GLA_glUniform4iv *)p; fn_glUniform4iv(q->a0, q->a1, q->a2); break; }
    case GLI_glUniform1f: { GLA_glUniform1f *q = (GLA_glUniform1f *)p; fn_glUniform1f(q->a0, q->a1); break; }
    case GLI_glUniform2f: { GLA_glUniform2f *q = (GLA_glUniform2f *)p; fn_glUniform2f(q->a0, q->a1, q->a2); break; }
    case GLI_glUniform1fv: { GLA_glUniform1fv *q = (GLA_glUniform1fv *)p; fn_glUniform1fv(q->a0, q->a1, q->a2); break; }
    case GLI_glUniform2fv: { GLA_glUniform2fv *q = (GLA_glUniform2fv *)p; fn_glUniform2fv(q->a0, q->a1, q->a2); break; }
    case GLI_glUniform3f: { GLA_glUniform3f *q = (GLA_glUniform3f *)p; fn_glUniform3f(q->a0, q->a1, q->a2, q->a3); break; }
    case GLI_glUniform4f: { GLA_glUniform4f *q = (GLA_glUniform4f *)p; fn_glUniform4f(q->a0, q->a1, q->a2, q->a3, q->a4); break; }
    case GLI_glUniform4i: { GLA_glUniform4i *q = (GLA_glUniform4i *)p; fn_glUniform4i(q->a0, q->a1, q->a2, q->a3, q->a4); break; }
    case GLI_glBindAttribLocation: { GLA_glBindAttribLocation *q = (GLA_glBindAttribLocation *)p; fn_glBindAttribLocation(q->a0, q->a1, q->a2); break; }
    case GLI_glGenVertexArrays: { GLA_glGenVertexArrays *q = (GLA_glGenVertexArrays *)p; fn_glGenVertexArrays(q->a0, q->a1); break; }
    case GLI_glBindVertexArray: { GLA_glBindVertexArray *q = (GLA_glBindVertexArray *)p; fn_glBindVertexArray(q->a0); break; }
    case GLI_glGenBuffers: { GLA_glGenBuffers *q = (GLA_glGenBuffers *)p; fn_glGenBuffers(q->a0, q->a1); break; }
    case GLI_glBindBuffer: { GLA_glBindBuffer *q = (GLA_glBindBuffer *)p; fn_glBindBuffer(q->a0, q->a1); break; }
    case GLI_glBufferData: { GLA_glBufferData *q = (GLA_glBufferData *)p; fn_glBufferData(q->a0, q->a1, q->a2, q->a3); break; }
    case GLI_glVertexAttribPointer: { GLA_glVertexAttribPointer *q = (GLA_glVertexAttribPointer *)p; fn_glVertexAttribPointer(q->a0, q->a1, q->a2, q->a3, q->a4, q->a5); break; }
    case GLI_glEnableVertexAttribArray: { GLA_glEnableVertexAttribArray *q = (GLA_glEnableVertexAttribArray *)p; fn_glEnableVertexAttribArray(q->a0); break; }
    case GLI_glDrawArrays: { GLA_glDrawArrays *q = (GLA_glDrawArrays *)p; fn_glDrawArrays(q->a0, q->a1, q->a2); break; }
    case GLI_glDrawElements: { GLA_glDrawElements *q = (GLA_glDrawElements *)p; fn_glDrawElements(q->a0, q->a1, q->a2, q->a3); break; }
    case GLI_glTexBuffer: { GLA_glTexBuffer *q = (GLA_glTexBuffer *)p; fn_glTexBuffer(q->a0, q->a1, q->a2); break; }
    case GLI_glGenQueries: { GLA_glGenQueries *q = (GLA_glGenQueries *)p; fn_glGenQueries(q->a0, q->a1); break; }
    case GLI_glBeginQuery: { GLA_glBeginQuery *q = (GLA_glBeginQuery *)p; fn_glBeginQuery(q->a0, q->a1); break; }
    case GLI_glEndQuery: { GLA_glEndQuery *q = (GLA_glEndQuery *)p; fn_glEndQuery(q->a0); break; }
    case GLI_glQueryCounter: { GLA_glQueryCounter *q = (GLA_glQueryCounter *)p; fn_glQueryCounter(q->a0, q->a1); break; }
    case GLI_glGetQueryObjectiv: { GLA_glGetQueryObjectiv *q = (GLA_glGetQueryObjectiv *)p; fn_glGetQueryObjectiv(q->a0, q->a1, q->a2); break; }
    case GLI_glGetQueryObjectui64v: { GLA_glGetQueryObjectui64v *q = (GLA_glGetQueryObjectui64v *)p; fn_glGetQueryObjectui64v(q->a0, q->a1, q->a2); break; }
    case GLI_glVertexAttribIPointer: { GLA_glVertexAttribIPointer *q = (GLA_glVertexAttribIPointer *)p; fn_glVertexAttribIPointer(q->a0, q->a1, q->a2, q->a3, q->a4); break; }
    case GLI_glVertexAttribI1ui: { GLA_glVertexAttribI1ui *q = (GLA_glVertexAttribI1ui *)p; fn_glVertexAttribI1ui(q->a0, q->a1); break; }
    case GLI_glGenFramebuffers: { GLA_glGenFramebuffers *q = (GLA_glGenFramebuffers *)p; fn_glGenFramebuffers(q->a0, q->a1); break; }
    case GLI_glDeleteFramebuffers: { GLA_glDeleteFramebuffers *q = (GLA_glDeleteFramebuffers *)p; fn_glDeleteFramebuffers(q->a0, q->a1); break; }
    case GLI_glBindFramebuffer: { GLA_glBindFramebuffer *q = (GLA_glBindFramebuffer *)p; fn_glBindFramebuffer(q->a0, q->a1); break; }
    case GLI_glFramebufferTexture2D: { GLA_glFramebufferTexture2D *q = (GLA_glFramebufferTexture2D *)p; fn_glFramebufferTexture2D(q->a0, q->a1, q->a2, q->a3, q->a4); break; }
    case GLI_glGenRenderbuffers: { GLA_glGenRenderbuffers *q = (GLA_glGenRenderbuffers *)p; fn_glGenRenderbuffers(q->a0, q->a1); break; }
    case GLI_glBindRenderbuffer: { GLA_glBindRenderbuffer *q = (GLA_glBindRenderbuffer *)p; fn_glBindRenderbuffer(q->a0, q->a1); break; }
    case GLI_glRenderbufferStorage: { GLA_glRenderbufferStorage *q = (GLA_glRenderbufferStorage *)p; fn_glRenderbufferStorage(q->a0, q->a1, q->a2, q->a3); break; }
    case GLI_glFramebufferRenderbuffer: { GLA_glFramebufferRenderbuffer *q = (GLA_glFramebufferRenderbuffer *)p; fn_glFramebufferRenderbuffer(q->a0, q->a1, q->a2, q->a3); break; }
    case GLI_glCheckFramebufferStatus: { GLA_glCheckFramebufferStatus *q = (GLA_glCheckFramebufferStatus *)p; q->ret = fn_glCheckFramebufferStatus(q->a0); break; }
    case GLI_glBlitFramebuffer: { GLA_glBlitFramebuffer *q = (GLA_glBlitFramebuffer *)p; fn_glBlitFramebuffer(q->a0, q->a1, q->a2, q->a3, q->a4, q->a5, q->a6, q->a7, q->a8, q->a9); break; }
    case GLI_glFenceSync: { GLA_glFenceSync *q = (GLA_glFenceSync *)p; q->ret = fn_glFenceSync(q->a0, q->a1); break; }
    case GLI_glClientWaitSync: { GLA_glClientWaitSync *q = (GLA_glClientWaitSync *)p; q->ret = fn_glClientWaitSync(q->a0, q->a1, q->a2); break; }
    case GLI_glDeleteSync: { GLA_glDeleteSync *q = (GLA_glDeleteSync *)p; fn_glDeleteSync(q->a0); break; }
    case GLI_glDeleteProgram: { GLA_glDeleteProgram *q = (GLA_glDeleteProgram *)p; fn_glDeleteProgram(q->a0); break; }
    case GLI_glDeleteShader: { GLA_glDeleteShader *q = (GLA_glDeleteShader *)p; fn_glDeleteShader(q->a0); break; }
    case GLI_glDetachShader: { GLA_glDetachShader *q = (GLA_glDetachShader *)p; fn_glDetachShader(q->a0, q->a1); break; }
    case GLI_glDeleteBuffers: { GLA_glDeleteBuffers *q = (GLA_glDeleteBuffers *)p; fn_glDeleteBuffers(q->a0, q->a1); break; }
    case GLI_glGetProgramBinary: { GLA_glGetProgramBinary *q = (GLA_glGetProgramBinary *)p; fn_glGetProgramBinary(q->a0, q->a1, q->a2, q->a3, q->a4); break; }
    case GLI_glProgramBinary: { GLA_glProgramBinary *q = (GLA_glProgramBinary *)p; fn_glProgramBinary(q->a0, q->a1, q->a2, q->a3); break; }
    case GLI_glProgramParameteri: { GLA_glProgramParameteri *q = (GLA_glProgramParameteri *)p; fn_glProgramParameteri(q->a0, q->a1, q->a2); break; }
    case GLI_glMaxShaderCompilerThreadsKHR: { GLA_glMaxShaderCompilerThreadsKHR *q = (GLA_glMaxShaderCompilerThreadsKHR *)p; fn_glMaxShaderCompilerThreadsKHR(q->a0); break; }
    case GLI_glMaxShaderCompilerThreadsARB: { GLA_glMaxShaderCompilerThreadsARB *q = (GLA_glMaxShaderCompilerThreadsARB *)p; fn_glMaxShaderCompilerThreadsARB(q->a0); break; }
    case GLI_glBufferStorage: { GLA_glBufferStorage *q = (GLA_glBufferStorage *)p; fn_glBufferStorage(q->a0, q->a1, q->a2, q->a3); break; }
    case GLI_glBindTextures: { GLA_glBindTextures *q = (GLA_glBindTextures *)p; fn_glBindTextures(q->a0, q->a1, q->a2); break; }
    case GLI_glLogicOp: { GLA_glLogicOp *q = (GLA_glLogicOp *)p; fn_glLogicOp(q->a0); break; }
    case GLI_glVertexAttribDivisor: { GLA_glVertexAttribDivisor *q = (GLA_glVertexAttribDivisor *)p; fn_glVertexAttribDivisor(q->a0, q->a1); break; }
    case GLI_glMultiDrawElementsIndirect: { GLA_glMultiDrawElementsIndirect *q = (GLA_glMultiDrawElementsIndirect *)p; fn_glMultiDrawElementsIndirect(q->a0, q->a1, q->a2, q->a3, q->a4); break; }
    default: break;
    }
}
void GLAPIENTRY rec_glViewport(GLint a0, GLint a1, GLsizei a2, GLsizei a3) {
    GLA_glViewport q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3;
    glr_put(GLI_glViewport, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glScissor(GLint a0, GLint a1, GLsizei a2, GLsizei a3) {
    GLA_glScissor q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3;
    glr_put(GLI_glScissor, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glEnable(GLenum a0) {
    GLA_glEnable q; q.a0 = a0;
    glr_put(GLI_glEnable, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glDisable(GLenum a0) {
    GLA_glDisable q; q.a0 = a0;
    glr_put(GLI_glDisable, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glClear(GLbitfield a0) {
    GLA_glClear q; q.a0 = a0;
    glr_put(GLI_glClear, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glClearColor(GLfloat a0, GLfloat a1, GLfloat a2, GLfloat a3) {
    GLA_glClearColor q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3;
    glr_put(GLI_glClearColor, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glClearDepth(GLdouble a0) {
    GLA_glClearDepth q; q.a0 = a0;
    glr_put(GLI_glClearDepth, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glColorMask(GLboolean a0, GLboolean a1, GLboolean a2, GLboolean a3) {
    GLA_glColorMask q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3;
    glr_put(GLI_glColorMask, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glDepthMask(GLboolean a0) {
    GLA_glDepthMask q; q.a0 = a0;
    glr_put(GLI_glDepthMask, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glDepthFunc(GLenum a0) {
    GLA_glDepthFunc q; q.a0 = a0;
    glr_put(GLI_glDepthFunc, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glBlendFunc(GLenum a0, GLenum a1) {
    GLA_glBlendFunc q; q.a0 = a0; q.a1 = a1;
    glr_put(GLI_glBlendFunc, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glBlendEquation(GLenum a0) {
    GLA_glBlendEquation q; q.a0 = a0;
    glr_put(GLI_glBlendEquation, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glBlendFuncSeparate(GLenum a0, GLenum a1, GLenum a2, GLenum a3) {
    GLA_glBlendFuncSeparate q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3;
    glr_put(GLI_glBlendFuncSeparate, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glBlendEquationSeparate(GLenum a0, GLenum a1) {
    GLA_glBlendEquationSeparate q; q.a0 = a0; q.a1 = a1;
    glr_put(GLI_glBlendEquationSeparate, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glCullFace(GLenum a0) {
    GLA_glCullFace q; q.a0 = a0;
    glr_put(GLI_glCullFace, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glFrontFace(GLenum a0) {
    GLA_glFrontFace q; q.a0 = a0;
    glr_put(GLI_glFrontFace, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glGenTextures(GLsizei a0, GLuint * a1) {
    GLA_glGenTextures q; q.a0 = a0; q.a1 = a1;
    glr_sync(GLI_glGenTextures, &q);
}
void GLAPIENTRY rec_glDeleteTextures(GLsizei a0, const GLuint * a1) {
    GLA_glDeleteTextures q; q.a0 = a0; q.a1 = a1; long long nb = a1 ? (long long)(a0 * 4) : 0;
    if (nb < 0 || nb > GLR_MAXCOPY) { glr_sync(GLI_glDeleteTextures, &q); return; }
    glr_put(GLI_glDeleteTextures, &q, sizeof q, (unsigned)nb, (const void *)a1, offsetof(GLA_glDeleteTextures, a1));
}
void GLAPIENTRY rec_glBindTexture(GLenum a0, GLuint a1) {
    GLA_glBindTexture q; q.a0 = a0; q.a1 = a1;
    glr_put(GLI_glBindTexture, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glTexImage2D(GLenum a0, GLint a1, GLint a2, GLsizei a3, GLsizei a4, GLint a5, GLenum a6, GLenum a7, const void * a8) {
    GLA_glTexImage2D q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3; q.a4 = a4; q.a5 = a5; q.a6 = a6; q.a7 = a7; q.a8 = a8; long long nb = a8 ? (long long)((a6 == 0x1908 && a7 == 0x1401) ? (long long)a3 * a4 * 4 : -1) : 0;
    if (nb < 0 || nb > GLR_MAXCOPY) { glr_sync(GLI_glTexImage2D, &q); return; }
    glr_put(GLI_glTexImage2D, &q, sizeof q, (unsigned)nb, (const void *)a8, offsetof(GLA_glTexImage2D, a8));
}
void GLAPIENTRY rec_glTexParameteri(GLenum a0, GLenum a1, GLint a2) {
    GLA_glTexParameteri q; q.a0 = a0; q.a1 = a1; q.a2 = a2;
    glr_put(GLI_glTexParameteri, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glTexParameterf(GLenum a0, GLenum a1, GLfloat a2) {
    GLA_glTexParameterf q; q.a0 = a0; q.a1 = a1; q.a2 = a2;
    glr_put(GLI_glTexParameterf, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glGenerateMipmap(GLenum a0) {
    GLA_glGenerateMipmap q; q.a0 = a0;
    glr_put(GLI_glGenerateMipmap, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glGetFloatv(GLenum a0, GLfloat * a1) {
    GLA_glGetFloatv q; q.a0 = a0; q.a1 = a1;
    glr_sync(GLI_glGetFloatv, &q);
}
GLboolean GLAPIENTRY rec_glIsEnabled(GLenum a0) {
    GLA_glIsEnabled q; q.a0 = a0;
    glr_sync(GLI_glIsEnabled, &q);
    return q.ret;
}
void GLAPIENTRY rec_glActiveTexture(GLenum a0) {
    GLA_glActiveTexture q; q.a0 = a0;
    glr_put(GLI_glActiveTexture, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glPixelStorei(GLenum a0, GLint a1) {
    GLA_glPixelStorei q; q.a0 = a0; q.a1 = a1;
    glr_put(GLI_glPixelStorei, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glReadPixels(GLint a0, GLint a1, GLsizei a2, GLsizei a3, GLenum a4, GLenum a5, void * a6) {
    GLA_glReadPixels q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3; q.a4 = a4; q.a5 = a5; q.a6 = a6;
    glr_sync(GLI_glReadPixels, &q);
}
GLenum GLAPIENTRY rec_glGetError(void) {
    GLA_glGetError q;
    glr_sync(GLI_glGetError, &q);
    return q.ret;
}
const GLubyte * GLAPIENTRY rec_glGetString(GLenum a0) {
    GLA_glGetString q; q.a0 = a0;
    glr_sync(GLI_glGetString, &q);
    return q.ret;
}
void GLAPIENTRY rec_glFinish(void) {
    GLA_glFinish q;
    glr_put(GLI_glFinish, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glFlush(void) {
    GLA_glFlush q;
    glr_put(GLI_glFlush, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glBufferSubData(GLenum a0, GLintptr a1, GLsizeiptr a2, const void * a3) {
    GLA_glBufferSubData q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3; long long nb = a3 ? (long long)((unsigned)a2) : 0;
    if (nb < 0 || nb > GLR_MAXCOPY) { glr_sync(GLI_glBufferSubData, &q); return; }
    glr_put(GLI_glBufferSubData, &q, sizeof q, (unsigned)nb, (const void *)a3, offsetof(GLA_glBufferSubData, a3));
}
void * GLAPIENTRY rec_glMapBufferRange(GLenum a0, GLintptr a1, GLsizeiptr a2, GLbitfield a3) {
    GLA_glMapBufferRange q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3;
    glr_sync(GLI_glMapBufferRange, &q);
    return q.ret;
}
GLboolean GLAPIENTRY rec_glUnmapBuffer(GLenum a0) {
    GLA_glUnmapBuffer q; q.a0 = a0;
    glr_sync(GLI_glUnmapBuffer, &q);
    return q.ret;
}
void GLAPIENTRY rec_glDrawElementsBaseVertex(GLenum a0, GLsizei a1, GLenum a2, const void * a3, GLint a4) {
    GLA_glDrawElementsBaseVertex q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3; q.a4 = a4;
    glr_put(GLI_glDrawElementsBaseVertex, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glCompressedTexImage2D(GLenum a0, GLint a1, GLenum a2, GLsizei a3, GLsizei a4, GLint a5, GLsizei a6, const void * a7) {
    GLA_glCompressedTexImage2D q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3; q.a4 = a4; q.a5 = a5; q.a6 = a6; q.a7 = a7; long long nb = a7 ? (long long)(a6) : 0;
    if (nb < 0 || nb > GLR_MAXCOPY) { glr_sync(GLI_glCompressedTexImage2D, &q); return; }
    glr_put(GLI_glCompressedTexImage2D, &q, sizeof q, (unsigned)nb, (const void *)a7, offsetof(GLA_glCompressedTexImage2D, a7));
}
const GLubyte * GLAPIENTRY rec_glGetStringi(GLenum a0, GLuint a1) {
    GLA_glGetStringi q; q.a0 = a0; q.a1 = a1;
    glr_sync(GLI_glGetStringi, &q);
    return q.ret;
}
void GLAPIENTRY rec_glGetIntegerv(GLenum a0, GLint * a1) {
    GLA_glGetIntegerv q; q.a0 = a0; q.a1 = a1;
    glr_sync(GLI_glGetIntegerv, &q);
}
GLuint GLAPIENTRY rec_glCreateShader(GLenum a0) {
    GLA_glCreateShader q; q.a0 = a0;
    glr_sync(GLI_glCreateShader, &q);
    return q.ret;
}
void GLAPIENTRY rec_glShaderSource(GLuint a0, GLsizei a1, const GLchar *const * a2, const GLint * a3) {
    GLA_glShaderSource q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3;
    glr_sync(GLI_glShaderSource, &q);
}
void GLAPIENTRY rec_glCompileShader(GLuint a0) {
    GLA_glCompileShader q; q.a0 = a0;
    glr_put(GLI_glCompileShader, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glGetShaderiv(GLuint a0, GLenum a1, GLint * a2) {
    GLA_glGetShaderiv q; q.a0 = a0; q.a1 = a1; q.a2 = a2;
    glr_sync(GLI_glGetShaderiv, &q);
}
void GLAPIENTRY rec_glGetShaderInfoLog(GLuint a0, GLsizei a1, GLsizei * a2, GLchar * a3) {
    GLA_glGetShaderInfoLog q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3;
    glr_sync(GLI_glGetShaderInfoLog, &q);
}
GLuint GLAPIENTRY rec_glCreateProgram(void) {
    GLA_glCreateProgram q;
    glr_sync(GLI_glCreateProgram, &q);
    return q.ret;
}
void GLAPIENTRY rec_glAttachShader(GLuint a0, GLuint a1) {
    GLA_glAttachShader q; q.a0 = a0; q.a1 = a1;
    glr_put(GLI_glAttachShader, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glLinkProgram(GLuint a0) {
    GLA_glLinkProgram q; q.a0 = a0;
    glr_put(GLI_glLinkProgram, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glGetProgramiv(GLuint a0, GLenum a1, GLint * a2) {
    GLA_glGetProgramiv q; q.a0 = a0; q.a1 = a1; q.a2 = a2;
    glr_sync(GLI_glGetProgramiv, &q);
}
void GLAPIENTRY rec_glGetProgramInfoLog(GLuint a0, GLsizei a1, GLsizei * a2, GLchar * a3) {
    GLA_glGetProgramInfoLog q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3;
    glr_sync(GLI_glGetProgramInfoLog, &q);
}
void GLAPIENTRY rec_glUseProgram(GLuint a0) {
    GLA_glUseProgram q; q.a0 = a0;
    glr_put(GLI_glUseProgram, &q, sizeof q, 0, 0, 0);
}
GLint GLAPIENTRY rec_glGetUniformLocation(GLuint a0, const GLchar * a1) {
    GLA_glGetUniformLocation q; q.a0 = a0; q.a1 = a1;
    glr_sync(GLI_glGetUniformLocation, &q);
    return q.ret;
}
void GLAPIENTRY rec_glUniform1i(GLint a0, GLint a1) {
    GLA_glUniform1i q; q.a0 = a0; q.a1 = a1;
    glr_put(GLI_glUniform1i, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glUniform1iv(GLint a0, GLsizei a1, const GLint * a2) {
    GLA_glUniform1iv q; q.a0 = a0; q.a1 = a1; q.a2 = a2; long long nb = a2 ? (long long)(a1 * 4) : 0;
    if (nb < 0 || nb > GLR_MAXCOPY) { glr_sync(GLI_glUniform1iv, &q); return; }
    glr_put(GLI_glUniform1iv, &q, sizeof q, (unsigned)nb, (const void *)a2, offsetof(GLA_glUniform1iv, a2));
}
void GLAPIENTRY rec_glUniform4iv(GLint a0, GLsizei a1, const GLint * a2) {
    GLA_glUniform4iv q; q.a0 = a0; q.a1 = a1; q.a2 = a2; long long nb = a2 ? (long long)(a1 * 16) : 0;
    if (nb < 0 || nb > GLR_MAXCOPY) { glr_sync(GLI_glUniform4iv, &q); return; }
    glr_put(GLI_glUniform4iv, &q, sizeof q, (unsigned)nb, (const void *)a2, offsetof(GLA_glUniform4iv, a2));
}
void GLAPIENTRY rec_glUniform1f(GLint a0, GLfloat a1) {
    GLA_glUniform1f q; q.a0 = a0; q.a1 = a1;
    glr_put(GLI_glUniform1f, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glUniform2f(GLint a0, GLfloat a1, GLfloat a2) {
    GLA_glUniform2f q; q.a0 = a0; q.a1 = a1; q.a2 = a2;
    glr_put(GLI_glUniform2f, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glUniform1fv(GLint a0, GLsizei a1, const GLfloat * a2) {
    GLA_glUniform1fv q; q.a0 = a0; q.a1 = a1; q.a2 = a2; long long nb = a2 ? (long long)(a1 * 4) : 0;
    if (nb < 0 || nb > GLR_MAXCOPY) { glr_sync(GLI_glUniform1fv, &q); return; }
    glr_put(GLI_glUniform1fv, &q, sizeof q, (unsigned)nb, (const void *)a2, offsetof(GLA_glUniform1fv, a2));
}
void GLAPIENTRY rec_glUniform2fv(GLint a0, GLsizei a1, const GLfloat * a2) {
    GLA_glUniform2fv q; q.a0 = a0; q.a1 = a1; q.a2 = a2; long long nb = a2 ? (long long)(a1 * 8) : 0;
    if (nb < 0 || nb > GLR_MAXCOPY) { glr_sync(GLI_glUniform2fv, &q); return; }
    glr_put(GLI_glUniform2fv, &q, sizeof q, (unsigned)nb, (const void *)a2, offsetof(GLA_glUniform2fv, a2));
}
void GLAPIENTRY rec_glUniform3f(GLint a0, GLfloat a1, GLfloat a2, GLfloat a3) {
    GLA_glUniform3f q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3;
    glr_put(GLI_glUniform3f, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glUniform4f(GLint a0, GLfloat a1, GLfloat a2, GLfloat a3, GLfloat a4) {
    GLA_glUniform4f q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3; q.a4 = a4;
    glr_put(GLI_glUniform4f, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glUniform4i(GLint a0, GLint a1, GLint a2, GLint a3, GLint a4) {
    GLA_glUniform4i q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3; q.a4 = a4;
    glr_put(GLI_glUniform4i, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glBindAttribLocation(GLuint a0, GLuint a1, const GLchar * a2) {
    GLA_glBindAttribLocation q; q.a0 = a0; q.a1 = a1; q.a2 = a2;
    glr_sync(GLI_glBindAttribLocation, &q);
}
void GLAPIENTRY rec_glGenVertexArrays(GLsizei a0, GLuint * a1) {
    GLA_glGenVertexArrays q; q.a0 = a0; q.a1 = a1;
    glr_sync(GLI_glGenVertexArrays, &q);
}
void GLAPIENTRY rec_glBindVertexArray(GLuint a0) {
    GLA_glBindVertexArray q; q.a0 = a0;
    glr_put(GLI_glBindVertexArray, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glGenBuffers(GLsizei a0, GLuint * a1) {
    GLA_glGenBuffers q; q.a0 = a0; q.a1 = a1;
    glr_sync(GLI_glGenBuffers, &q);
}
void GLAPIENTRY rec_glBindBuffer(GLenum a0, GLuint a1) {
    GLA_glBindBuffer q; q.a0 = a0; q.a1 = a1;
    glr_put(GLI_glBindBuffer, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glBufferData(GLenum a0, GLsizeiptr a1, const void * a2, GLenum a3) {
    GLA_glBufferData q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3; long long nb = a2 ? (long long)((unsigned)a1) : 0;
    if (nb < 0 || nb > GLR_MAXCOPY) { glr_sync(GLI_glBufferData, &q); return; }
    glr_put(GLI_glBufferData, &q, sizeof q, (unsigned)nb, (const void *)a2, offsetof(GLA_glBufferData, a2));
}
void GLAPIENTRY rec_glVertexAttribPointer(GLuint a0, GLint a1, GLenum a2, GLboolean a3, GLsizei a4, const void * a5) {
    GLA_glVertexAttribPointer q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3; q.a4 = a4; q.a5 = a5;
    glr_put(GLI_glVertexAttribPointer, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glEnableVertexAttribArray(GLuint a0) {
    GLA_glEnableVertexAttribArray q; q.a0 = a0;
    glr_put(GLI_glEnableVertexAttribArray, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glDrawArrays(GLenum a0, GLint a1, GLsizei a2) {
    GLA_glDrawArrays q; q.a0 = a0; q.a1 = a1; q.a2 = a2;
    glr_put(GLI_glDrawArrays, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glDrawElements(GLenum a0, GLsizei a1, GLenum a2, const void * a3) {
    GLA_glDrawElements q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3;
    glr_put(GLI_glDrawElements, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glTexBuffer(GLenum a0, GLenum a1, GLuint a2) {
    GLA_glTexBuffer q; q.a0 = a0; q.a1 = a1; q.a2 = a2;
    glr_put(GLI_glTexBuffer, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glGenQueries(GLsizei a0, GLuint * a1) {
    GLA_glGenQueries q; q.a0 = a0; q.a1 = a1;
    glr_sync(GLI_glGenQueries, &q);
}
void GLAPIENTRY rec_glBeginQuery(GLenum a0, GLuint a1) {
    GLA_glBeginQuery q; q.a0 = a0; q.a1 = a1;
    glr_put(GLI_glBeginQuery, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glEndQuery(GLenum a0) {
    GLA_glEndQuery q; q.a0 = a0;
    glr_put(GLI_glEndQuery, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glQueryCounter(GLuint a0, GLenum a1) {
    GLA_glQueryCounter q; q.a0 = a0; q.a1 = a1;
    glr_put(GLI_glQueryCounter, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glGetQueryObjectiv(GLuint a0, GLenum a1, GLint * a2) {
    GLA_glGetQueryObjectiv q; q.a0 = a0; q.a1 = a1; q.a2 = a2;
    glr_sync(GLI_glGetQueryObjectiv, &q);
}
void GLAPIENTRY rec_glGetQueryObjectui64v(GLuint a0, GLenum a1, unsigned long long * a2) {
    GLA_glGetQueryObjectui64v q; q.a0 = a0; q.a1 = a1; q.a2 = a2;
    glr_sync(GLI_glGetQueryObjectui64v, &q);
}
void GLAPIENTRY rec_glVertexAttribIPointer(GLuint a0, GLint a1, GLenum a2, GLsizei a3, const void * a4) {
    GLA_glVertexAttribIPointer q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3; q.a4 = a4;
    glr_put(GLI_glVertexAttribIPointer, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glVertexAttribI1ui(GLuint a0, GLuint a1) {
    GLA_glVertexAttribI1ui q; q.a0 = a0; q.a1 = a1;
    glr_put(GLI_glVertexAttribI1ui, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glGenFramebuffers(GLsizei a0, GLuint * a1) {
    GLA_glGenFramebuffers q; q.a0 = a0; q.a1 = a1;
    glr_sync(GLI_glGenFramebuffers, &q);
}
void GLAPIENTRY rec_glDeleteFramebuffers(GLsizei a0, const GLuint * a1) {
    GLA_glDeleteFramebuffers q; q.a0 = a0; q.a1 = a1; long long nb = a1 ? (long long)(a0 * 4) : 0;
    if (nb < 0 || nb > GLR_MAXCOPY) { glr_sync(GLI_glDeleteFramebuffers, &q); return; }
    glr_put(GLI_glDeleteFramebuffers, &q, sizeof q, (unsigned)nb, (const void *)a1, offsetof(GLA_glDeleteFramebuffers, a1));
}
void GLAPIENTRY rec_glBindFramebuffer(GLenum a0, GLuint a1) {
    GLA_glBindFramebuffer q; q.a0 = a0; q.a1 = a1;
    glr_put(GLI_glBindFramebuffer, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glFramebufferTexture2D(GLenum a0, GLenum a1, GLenum a2, GLuint a3, GLint a4) {
    GLA_glFramebufferTexture2D q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3; q.a4 = a4;
    glr_put(GLI_glFramebufferTexture2D, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glGenRenderbuffers(GLsizei a0, GLuint * a1) {
    GLA_glGenRenderbuffers q; q.a0 = a0; q.a1 = a1;
    glr_sync(GLI_glGenRenderbuffers, &q);
}
void GLAPIENTRY rec_glBindRenderbuffer(GLenum a0, GLuint a1) {
    GLA_glBindRenderbuffer q; q.a0 = a0; q.a1 = a1;
    glr_put(GLI_glBindRenderbuffer, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glRenderbufferStorage(GLenum a0, GLenum a1, GLsizei a2, GLsizei a3) {
    GLA_glRenderbufferStorage q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3;
    glr_put(GLI_glRenderbufferStorage, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glFramebufferRenderbuffer(GLenum a0, GLenum a1, GLenum a2, GLuint a3) {
    GLA_glFramebufferRenderbuffer q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3;
    glr_put(GLI_glFramebufferRenderbuffer, &q, sizeof q, 0, 0, 0);
}
GLenum GLAPIENTRY rec_glCheckFramebufferStatus(GLenum a0) {
    GLA_glCheckFramebufferStatus q; q.a0 = a0;
    glr_sync(GLI_glCheckFramebufferStatus, &q);
    return q.ret;
}
void GLAPIENTRY rec_glBlitFramebuffer(GLint a0, GLint a1, GLint a2, GLint a3, GLint a4, GLint a5, GLint a6, GLint a7, GLbitfield a8, GLenum a9) {
    GLA_glBlitFramebuffer q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3; q.a4 = a4; q.a5 = a5; q.a6 = a6; q.a7 = a7; q.a8 = a8; q.a9 = a9;
    glr_put(GLI_glBlitFramebuffer, &q, sizeof q, 0, 0, 0);
}
GLsync GLAPIENTRY rec_glFenceSync(GLenum a0, GLbitfield a1) {
    GLA_glFenceSync q; q.a0 = a0; q.a1 = a1;
    glr_sync(GLI_glFenceSync, &q);
    return q.ret;
}
GLenum GLAPIENTRY rec_glClientWaitSync(GLsync a0, GLbitfield a1, GLuint64 a2) {
    GLA_glClientWaitSync q; q.a0 = a0; q.a1 = a1; q.a2 = a2;
    glr_sync(GLI_glClientWaitSync, &q);
    return q.ret;
}
void GLAPIENTRY rec_glDeleteSync(GLsync a0) {
    GLA_glDeleteSync q; q.a0 = a0;
    glr_put(GLI_glDeleteSync, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glDeleteProgram(GLuint a0) {
    GLA_glDeleteProgram q; q.a0 = a0;
    glr_put(GLI_glDeleteProgram, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glDeleteShader(GLuint a0) {
    GLA_glDeleteShader q; q.a0 = a0;
    glr_put(GLI_glDeleteShader, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glDetachShader(GLuint a0, GLuint a1) {
    GLA_glDetachShader q; q.a0 = a0; q.a1 = a1;
    glr_put(GLI_glDetachShader, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glDeleteBuffers(GLsizei a0, const GLuint * a1) {
    GLA_glDeleteBuffers q; q.a0 = a0; q.a1 = a1; long long nb = a1 ? (long long)(a0 * 4) : 0;
    if (nb < 0 || nb > GLR_MAXCOPY) { glr_sync(GLI_glDeleteBuffers, &q); return; }
    glr_put(GLI_glDeleteBuffers, &q, sizeof q, (unsigned)nb, (const void *)a1, offsetof(GLA_glDeleteBuffers, a1));
}
void GLAPIENTRY rec_glGetProgramBinary(GLuint a0, GLsizei a1, GLsizei * a2, GLenum * a3, void * a4) {
    GLA_glGetProgramBinary q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3; q.a4 = a4;
    glr_sync(GLI_glGetProgramBinary, &q);
}
void GLAPIENTRY rec_glProgramBinary(GLuint a0, GLenum a1, const void * a2, GLsizei a3) {
    GLA_glProgramBinary q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3;
    glr_sync(GLI_glProgramBinary, &q);
}
void GLAPIENTRY rec_glProgramParameteri(GLuint a0, GLenum a1, GLint a2) {
    GLA_glProgramParameteri q; q.a0 = a0; q.a1 = a1; q.a2 = a2;
    glr_put(GLI_glProgramParameteri, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glMaxShaderCompilerThreadsKHR(GLuint a0) {
    GLA_glMaxShaderCompilerThreadsKHR q; q.a0 = a0;
    glr_put(GLI_glMaxShaderCompilerThreadsKHR, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glMaxShaderCompilerThreadsARB(GLuint a0) {
    GLA_glMaxShaderCompilerThreadsARB q; q.a0 = a0;
    glr_put(GLI_glMaxShaderCompilerThreadsARB, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glBufferStorage(GLenum a0, GLsizeiptr a1, const void * a2, GLbitfield a3) {
    GLA_glBufferStorage q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3; long long nb = a2 ? (long long)(a1) : 0;
    if (nb < 0 || nb > GLR_MAXCOPY) { glr_sync(GLI_glBufferStorage, &q); return; }
    glr_put(GLI_glBufferStorage, &q, sizeof q, (unsigned)nb, (const void *)a2, offsetof(GLA_glBufferStorage, a2));
}
void GLAPIENTRY rec_glBindTextures(GLuint a0, GLsizei a1, const GLuint * a2) {
    GLA_glBindTextures q; q.a0 = a0; q.a1 = a1; q.a2 = a2; long long nb = a2 ? (long long)(a1 * 4) : 0;
    if (nb < 0 || nb > GLR_MAXCOPY) { glr_sync(GLI_glBindTextures, &q); return; }
    glr_put(GLI_glBindTextures, &q, sizeof q, (unsigned)nb, (const void *)a2, offsetof(GLA_glBindTextures, a2));
}
void GLAPIENTRY rec_glLogicOp(GLenum a0) {
    GLA_glLogicOp q; q.a0 = a0;
    glr_put(GLI_glLogicOp, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glVertexAttribDivisor(GLuint a0, GLuint a1) {
    GLA_glVertexAttribDivisor q; q.a0 = a0; q.a1 = a1;
    glr_put(GLI_glVertexAttribDivisor, &q, sizeof q, 0, 0, 0);
}
void GLAPIENTRY rec_glMultiDrawElementsIndirect(GLenum a0, GLenum a1, const void * a2, GLsizei a3, GLsizei a4) {
    GLA_glMultiDrawElementsIndirect q; q.a0 = a0; q.a1 = a1; q.a2 = a2; q.a3 = a3; q.a4 = a4;
    glr_put(GLI_glMultiDrawElementsIndirect, &q, sizeof q, 0, 0, 0);
}
