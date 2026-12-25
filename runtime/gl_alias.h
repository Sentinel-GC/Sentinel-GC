

#pragma once

#ifdef _MSC_VER
#define GLREC_TLS __declspec(thread)
#else
#define GLREC_TLS __thread
#endif
extern GLREC_TLS int gl_rec_on;
extern void GLAPIENTRY rec_glViewport(GLint, GLint, GLsizei, GLsizei);
extern void GLAPIENTRY rec_glScissor(GLint, GLint, GLsizei, GLsizei);
extern void GLAPIENTRY rec_glEnable(GLenum);
extern void GLAPIENTRY rec_glDisable(GLenum);
extern void GLAPIENTRY rec_glClear(GLbitfield);
extern void GLAPIENTRY rec_glClearColor(GLfloat, GLfloat, GLfloat, GLfloat);
extern void GLAPIENTRY rec_glClearDepth(GLdouble);
extern void GLAPIENTRY rec_glColorMask(GLboolean, GLboolean, GLboolean, GLboolean);
extern void GLAPIENTRY rec_glDepthMask(GLboolean);
extern void GLAPIENTRY rec_glDepthFunc(GLenum);
extern void GLAPIENTRY rec_glBlendFunc(GLenum, GLenum);
extern void GLAPIENTRY rec_glBlendEquation(GLenum);
extern void GLAPIENTRY rec_glBlendFuncSeparate(GLenum, GLenum, GLenum, GLenum);
extern void GLAPIENTRY rec_glBlendEquationSeparate(GLenum, GLenum);
extern void GLAPIENTRY rec_glCullFace(GLenum);
extern void GLAPIENTRY rec_glFrontFace(GLenum);
extern void GLAPIENTRY rec_glGenTextures(GLsizei, GLuint *);
extern void GLAPIENTRY rec_glDeleteTextures(GLsizei, const GLuint *);
extern void GLAPIENTRY rec_glBindTexture(GLenum, GLuint);
extern void GLAPIENTRY rec_glTexImage2D(GLenum, GLint, GLint, GLsizei, GLsizei, GLint, GLenum, GLenum, const void *);
extern void GLAPIENTRY rec_glTexParameteri(GLenum, GLenum, GLint);
extern void GLAPIENTRY rec_glTexParameterf(GLenum, GLenum, GLfloat);
extern void GLAPIENTRY rec_glGenerateMipmap(GLenum);
extern void GLAPIENTRY rec_glGetFloatv(GLenum, GLfloat *);
extern GLboolean GLAPIENTRY rec_glIsEnabled(GLenum);
extern void GLAPIENTRY rec_glActiveTexture(GLenum);
extern void GLAPIENTRY rec_glPixelStorei(GLenum, GLint);
extern void GLAPIENTRY rec_glReadPixels(GLint, GLint, GLsizei, GLsizei, GLenum, GLenum, void *);
extern GLenum GLAPIENTRY rec_glGetError(void);
extern const GLubyte * GLAPIENTRY rec_glGetString(GLenum);
extern void GLAPIENTRY rec_glFinish(void);
extern void GLAPIENTRY rec_glFlush(void);
extern void GLAPIENTRY rec_glBufferSubData(GLenum, GLintptr, GLsizeiptr, const void *);
extern void * GLAPIENTRY rec_glMapBufferRange(GLenum, GLintptr, GLsizeiptr, GLbitfield);
extern GLboolean GLAPIENTRY rec_glUnmapBuffer(GLenum);
extern void GLAPIENTRY rec_glDrawElementsBaseVertex(GLenum, GLsizei, GLenum, const void *, GLint);
extern void GLAPIENTRY rec_glCompressedTexImage2D(GLenum, GLint, GLenum, GLsizei, GLsizei, GLint, GLsizei, const void *);
extern const GLubyte * GLAPIENTRY rec_glGetStringi(GLenum, GLuint);
extern void GLAPIENTRY rec_glGetIntegerv(GLenum, GLint *);
extern GLuint GLAPIENTRY rec_glCreateShader(GLenum);
extern void GLAPIENTRY rec_glShaderSource(GLuint, GLsizei, const GLchar *const *, const GLint *);
extern void GLAPIENTRY rec_glCompileShader(GLuint);
extern void GLAPIENTRY rec_glGetShaderiv(GLuint, GLenum, GLint *);
extern void GLAPIENTRY rec_glGetShaderInfoLog(GLuint, GLsizei, GLsizei *, GLchar *);
extern GLuint GLAPIENTRY rec_glCreateProgram(void);
extern void GLAPIENTRY rec_glAttachShader(GLuint, GLuint);
extern void GLAPIENTRY rec_glLinkProgram(GLuint);
extern void GLAPIENTRY rec_glGetProgramiv(GLuint, GLenum, GLint *);
extern void GLAPIENTRY rec_glGetProgramInfoLog(GLuint, GLsizei, GLsizei *, GLchar *);
extern void GLAPIENTRY rec_glUseProgram(GLuint);
extern GLint GLAPIENTRY rec_glGetUniformLocation(GLuint, const GLchar *);
extern void GLAPIENTRY rec_glUniform1i(GLint, GLint);
extern void GLAPIENTRY rec_glUniform1iv(GLint, GLsizei, const GLint *);
extern void GLAPIENTRY rec_glUniform4iv(GLint, GLsizei, const GLint *);
extern void GLAPIENTRY rec_glUniform1f(GLint, GLfloat);
extern void GLAPIENTRY rec_glUniform2f(GLint, GLfloat, GLfloat);
extern void GLAPIENTRY rec_glUniform1fv(GLint, GLsizei, const GLfloat *);
extern void GLAPIENTRY rec_glUniform2fv(GLint, GLsizei, const GLfloat *);
extern void GLAPIENTRY rec_glUniform3f(GLint, GLfloat, GLfloat, GLfloat);
extern void GLAPIENTRY rec_glUniform4f(GLint, GLfloat, GLfloat, GLfloat, GLfloat);
extern void GLAPIENTRY rec_glUniform4i(GLint, GLint, GLint, GLint, GLint);
extern void GLAPIENTRY rec_glBindAttribLocation(GLuint, GLuint, const GLchar *);
extern void GLAPIENTRY rec_glGenVertexArrays(GLsizei, GLuint *);
extern void GLAPIENTRY rec_glBindVertexArray(GLuint);
extern void GLAPIENTRY rec_glGenBuffers(GLsizei, GLuint *);
extern void GLAPIENTRY rec_glBindBuffer(GLenum, GLuint);
extern void GLAPIENTRY rec_glBufferData(GLenum, GLsizeiptr, const void *, GLenum);
extern void GLAPIENTRY rec_glVertexAttribPointer(GLuint, GLint, GLenum, GLboolean, GLsizei, const void *);
extern void GLAPIENTRY rec_glEnableVertexAttribArray(GLuint);
extern void GLAPIENTRY rec_glDrawArrays(GLenum, GLint, GLsizei);
extern void GLAPIENTRY rec_glDrawElements(GLenum, GLsizei, GLenum, const void *);
extern void GLAPIENTRY rec_glTexBuffer(GLenum, GLenum, GLuint);
extern void GLAPIENTRY rec_glGenQueries(GLsizei, GLuint *);
extern void GLAPIENTRY rec_glBeginQuery(GLenum, GLuint);
extern void GLAPIENTRY rec_glEndQuery(GLenum);
extern void GLAPIENTRY rec_glQueryCounter(GLuint, GLenum);
extern void GLAPIENTRY rec_glGetQueryObjectiv(GLuint, GLenum, GLint *);
extern void GLAPIENTRY rec_glGetQueryObjectui64v(GLuint, GLenum, unsigned long long *);
extern void GLAPIENTRY rec_glVertexAttribIPointer(GLuint, GLint, GLenum, GLsizei, const void *);
extern void GLAPIENTRY rec_glVertexAttribI1ui(GLuint, GLuint);
extern void GLAPIENTRY rec_glGenFramebuffers(GLsizei, GLuint *);
extern void GLAPIENTRY rec_glDeleteFramebuffers(GLsizei, const GLuint *);
extern void GLAPIENTRY rec_glBindFramebuffer(GLenum, GLuint);
extern void GLAPIENTRY rec_glFramebufferTexture2D(GLenum, GLenum, GLenum, GLuint, GLint);
extern void GLAPIENTRY rec_glGenRenderbuffers(GLsizei, GLuint *);
extern void GLAPIENTRY rec_glBindRenderbuffer(GLenum, GLuint);
extern void GLAPIENTRY rec_glRenderbufferStorage(GLenum, GLenum, GLsizei, GLsizei);
extern void GLAPIENTRY rec_glFramebufferRenderbuffer(GLenum, GLenum, GLenum, GLuint);
extern GLenum GLAPIENTRY rec_glCheckFramebufferStatus(GLenum);
extern void GLAPIENTRY rec_glBlitFramebuffer(GLint, GLint, GLint, GLint, GLint, GLint, GLint, GLint, GLbitfield, GLenum);
extern GLsync GLAPIENTRY rec_glFenceSync(GLenum, GLbitfield);
extern GLenum GLAPIENTRY rec_glClientWaitSync(GLsync, GLbitfield, GLuint64);
extern void GLAPIENTRY rec_glDeleteSync(GLsync);
extern void GLAPIENTRY rec_glDeleteProgram(GLuint);
extern void GLAPIENTRY rec_glDeleteShader(GLuint);
extern void GLAPIENTRY rec_glDetachShader(GLuint, GLuint);
extern void GLAPIENTRY rec_glDeleteBuffers(GLsizei, const GLuint *);
extern void GLAPIENTRY rec_glGetProgramBinary(GLuint, GLsizei, GLsizei *, GLenum *, void *);
extern void GLAPIENTRY rec_glProgramBinary(GLuint, GLenum, const void *, GLsizei);
extern void GLAPIENTRY rec_glProgramParameteri(GLuint, GLenum, GLint);
extern void GLAPIENTRY rec_glMaxShaderCompilerThreadsKHR(GLuint);
extern void GLAPIENTRY rec_glMaxShaderCompilerThreadsARB(GLuint);
extern void GLAPIENTRY rec_glBufferStorage(GLenum, GLsizeiptr, const void *, GLbitfield);
extern void GLAPIENTRY rec_glBindTextures(GLuint, GLsizei, const GLuint *);
extern void GLAPIENTRY rec_glLogicOp(GLenum);
extern void GLAPIENTRY rec_glVertexAttribDivisor(GLuint, GLuint);
extern void GLAPIENTRY rec_glMultiDrawElementsIndirect(GLenum, GLenum, const void *, GLsizei, GLsizei);
#define glViewport (g_gl_calls[GLI_glViewport]++, gl_rec_on ? rec_glViewport : fn_glViewport)
#define glScissor (g_gl_calls[GLI_glScissor]++, gl_rec_on ? rec_glScissor : fn_glScissor)
#define glEnable (g_gl_calls[GLI_glEnable]++, gl_rec_on ? rec_glEnable : fn_glEnable)
#define glDisable (g_gl_calls[GLI_glDisable]++, gl_rec_on ? rec_glDisable : fn_glDisable)
#define glClear (g_gl_calls[GLI_glClear]++, gl_rec_on ? rec_glClear : fn_glClear)
#define glClearColor (g_gl_calls[GLI_glClearColor]++, gl_rec_on ? rec_glClearColor : fn_glClearColor)
#define glClearDepth (g_gl_calls[GLI_glClearDepth]++, gl_rec_on ? rec_glClearDepth : fn_glClearDepth)
#define glColorMask (g_gl_calls[GLI_glColorMask]++, gl_rec_on ? rec_glColorMask : fn_glColorMask)
#define glDepthMask (g_gl_calls[GLI_glDepthMask]++, gl_rec_on ? rec_glDepthMask : fn_glDepthMask)
#define glDepthFunc (g_gl_calls[GLI_glDepthFunc]++, gl_rec_on ? rec_glDepthFunc : fn_glDepthFunc)
#define glBlendFunc (g_gl_calls[GLI_glBlendFunc]++, gl_rec_on ? rec_glBlendFunc : fn_glBlendFunc)
#define glBlendEquation (g_gl_calls[GLI_glBlendEquation]++, gl_rec_on ? rec_glBlendEquation : fn_glBlendEquation)
#define glBlendFuncSeparate (g_gl_calls[GLI_glBlendFuncSeparate]++, gl_rec_on ? rec_glBlendFuncSeparate : fn_glBlendFuncSeparate)
#define glBlendEquationSeparate (g_gl_calls[GLI_glBlendEquationSeparate]++, gl_rec_on ? rec_glBlendEquationSeparate : fn_glBlendEquationSeparate)
#define glCullFace (g_gl_calls[GLI_glCullFace]++, gl_rec_on ? rec_glCullFace : fn_glCullFace)
#define glFrontFace (g_gl_calls[GLI_glFrontFace]++, gl_rec_on ? rec_glFrontFace : fn_glFrontFace)
#define glGenTextures (g_gl_calls[GLI_glGenTextures]++, gl_rec_on ? rec_glGenTextures : fn_glGenTextures)
#define glDeleteTextures (g_gl_calls[GLI_glDeleteTextures]++, gl_rec_on ? rec_glDeleteTextures : fn_glDeleteTextures)
#define glBindTexture (g_gl_calls[GLI_glBindTexture]++, gl_rec_on ? rec_glBindTexture : fn_glBindTexture)
#define glTexImage2D (g_gl_calls[GLI_glTexImage2D]++, gl_rec_on ? rec_glTexImage2D : fn_glTexImage2D)
#define glTexParameteri (g_gl_calls[GLI_glTexParameteri]++, gl_rec_on ? rec_glTexParameteri : fn_glTexParameteri)
#define glTexParameterf (g_gl_calls[GLI_glTexParameterf]++, gl_rec_on ? rec_glTexParameterf : fn_glTexParameterf)
#define glGenerateMipmap (g_gl_calls[GLI_glGenerateMipmap]++, gl_rec_on ? rec_glGenerateMipmap : fn_glGenerateMipmap)
#define glGetFloatv (g_gl_calls[GLI_glGetFloatv]++, gl_rec_on ? rec_glGetFloatv : fn_glGetFloatv)
#define glIsEnabled (g_gl_calls[GLI_glIsEnabled]++, gl_rec_on ? rec_glIsEnabled : fn_glIsEnabled)
#define glActiveTexture (g_gl_calls[GLI_glActiveTexture]++, gl_rec_on ? rec_glActiveTexture : fn_glActiveTexture)
#define glPixelStorei (g_gl_calls[GLI_glPixelStorei]++, gl_rec_on ? rec_glPixelStorei : fn_glPixelStorei)
#define glReadPixels (g_gl_calls[GLI_glReadPixels]++, gl_rec_on ? rec_glReadPixels : fn_glReadPixels)
#define glGetError (g_gl_calls[GLI_glGetError]++, gl_rec_on ? rec_glGetError : fn_glGetError)
#define glGetString (g_gl_calls[GLI_glGetString]++, gl_rec_on ? rec_glGetString : fn_glGetString)
#define glFinish (g_gl_calls[GLI_glFinish]++, gl_rec_on ? rec_glFinish : fn_glFinish)
#define glFlush (g_gl_calls[GLI_glFlush]++, gl_rec_on ? rec_glFlush : fn_glFlush)
#define glBufferSubData (g_gl_calls[GLI_glBufferSubData]++, gl_rec_on ? rec_glBufferSubData : fn_glBufferSubData)
#define glMapBufferRange (g_gl_calls[GLI_glMapBufferRange]++, gl_rec_on ? rec_glMapBufferRange : fn_glMapBufferRange)
#define glUnmapBuffer (g_gl_calls[GLI_glUnmapBuffer]++, gl_rec_on ? rec_glUnmapBuffer : fn_glUnmapBuffer)
#define glDrawElementsBaseVertex (g_gl_calls[GLI_glDrawElementsBaseVertex]++, gl_rec_on ? rec_glDrawElementsBaseVertex : fn_glDrawElementsBaseVertex)
#define glCompressedTexImage2D (g_gl_calls[GLI_glCompressedTexImage2D]++, gl_rec_on ? rec_glCompressedTexImage2D : fn_glCompressedTexImage2D)
#define glGetStringi (g_gl_calls[GLI_glGetStringi]++, gl_rec_on ? rec_glGetStringi : fn_glGetStringi)
#define glGetIntegerv (g_gl_calls[GLI_glGetIntegerv]++, gl_rec_on ? rec_glGetIntegerv : fn_glGetIntegerv)
#define glCreateShader (g_gl_calls[GLI_glCreateShader]++, gl_rec_on ? rec_glCreateShader : fn_glCreateShader)
#define glShaderSource (g_gl_calls[GLI_glShaderSource]++, gl_rec_on ? rec_glShaderSource : fn_glShaderSource)
#define glCompileShader (g_gl_calls[GLI_glCompileShader]++, gl_rec_on ? rec_glCompileShader : fn_glCompileShader)
#define glGetShaderiv (g_gl_calls[GLI_glGetShaderiv]++, gl_rec_on ? rec_glGetShaderiv : fn_glGetShaderiv)
#define glGetShaderInfoLog (g_gl_calls[GLI_glGetShaderInfoLog]++, gl_rec_on ? rec_glGetShaderInfoLog : fn_glGetShaderInfoLog)
#define glCreateProgram (g_gl_calls[GLI_glCreateProgram]++, gl_rec_on ? rec_glCreateProgram : fn_glCreateProgram)
#define glAttachShader (g_gl_calls[GLI_glAttachShader]++, gl_rec_on ? rec_glAttachShader : fn_glAttachShader)
#define glLinkProgram (g_gl_calls[GLI_glLinkProgram]++, gl_rec_on ? rec_glLinkProgram : fn_glLinkProgram)
#define glGetProgramiv (g_gl_calls[GLI_glGetProgramiv]++, gl_rec_on ? rec_glGetProgramiv : fn_glGetProgramiv)
#define glGetProgramInfoLog (g_gl_calls[GLI_glGetProgramInfoLog]++, gl_rec_on ? rec_glGetProgramInfoLog : fn_glGetProgramInfoLog)
#define glUseProgram (g_gl_calls[GLI_glUseProgram]++, gl_rec_on ? rec_glUseProgram : fn_glUseProgram)
#define glGetUniformLocation (g_gl_calls[GLI_glGetUniformLocation]++, gl_rec_on ? rec_glGetUniformLocation : fn_glGetUniformLocation)
#define glUniform1i (g_gl_calls[GLI_glUniform1i]++, gl_rec_on ? rec_glUniform1i : fn_glUniform1i)
#define glUniform1iv (g_gl_calls[GLI_glUniform1iv]++, gl_rec_on ? rec_glUniform1iv : fn_glUniform1iv)
#define glUniform4iv (g_gl_calls[GLI_glUniform4iv]++, gl_rec_on ? rec_glUniform4iv : fn_glUniform4iv)
#define glUniform1f (g_gl_calls[GLI_glUniform1f]++, gl_rec_on ? rec_glUniform1f : fn_glUniform1f)
#define glUniform2f (g_gl_calls[GLI_glUniform2f]++, gl_rec_on ? rec_glUniform2f : fn_glUniform2f)
#define glUniform1fv (g_gl_calls[GLI_glUniform1fv]++, gl_rec_on ? rec_glUniform1fv : fn_glUniform1fv)
#define glUniform2fv (g_gl_calls[GLI_glUniform2fv]++, gl_rec_on ? rec_glUniform2fv : fn_glUniform2fv)
#define glUniform3f (g_gl_calls[GLI_glUniform3f]++, gl_rec_on ? rec_glUniform3f : fn_glUniform3f)
#define glUniform4f (g_gl_calls[GLI_glUniform4f]++, gl_rec_on ? rec_glUniform4f : fn_glUniform4f)
#define glUniform4i (g_gl_calls[GLI_glUniform4i]++, gl_rec_on ? rec_glUniform4i : fn_glUniform4i)
#define glBindAttribLocation (g_gl_calls[GLI_glBindAttribLocation]++, gl_rec_on ? rec_glBindAttribLocation : fn_glBindAttribLocation)
#define glGenVertexArrays (g_gl_calls[GLI_glGenVertexArrays]++, gl_rec_on ? rec_glGenVertexArrays : fn_glGenVertexArrays)
#define glBindVertexArray (g_gl_calls[GLI_glBindVertexArray]++, gl_rec_on ? rec_glBindVertexArray : fn_glBindVertexArray)
#define glGenBuffers (g_gl_calls[GLI_glGenBuffers]++, gl_rec_on ? rec_glGenBuffers : fn_glGenBuffers)
#define glBindBuffer (g_gl_calls[GLI_glBindBuffer]++, gl_rec_on ? rec_glBindBuffer : fn_glBindBuffer)
#define glBufferData (g_gl_calls[GLI_glBufferData]++, gl_rec_on ? rec_glBufferData : fn_glBufferData)
#define glVertexAttribPointer (g_gl_calls[GLI_glVertexAttribPointer]++, gl_rec_on ? rec_glVertexAttribPointer : fn_glVertexAttribPointer)
#define glEnableVertexAttribArray (g_gl_calls[GLI_glEnableVertexAttribArray]++, gl_rec_on ? rec_glEnableVertexAttribArray : fn_glEnableVertexAttribArray)
#define glDrawArrays (g_gl_calls[GLI_glDrawArrays]++, gl_rec_on ? rec_glDrawArrays : fn_glDrawArrays)
#define glDrawElements (g_gl_calls[GLI_glDrawElements]++, gl_rec_on ? rec_glDrawElements : fn_glDrawElements)
#define glTexBuffer (g_gl_calls[GLI_glTexBuffer]++, gl_rec_on ? rec_glTexBuffer : fn_glTexBuffer)
#define glGenQueries (g_gl_calls[GLI_glGenQueries]++, gl_rec_on ? rec_glGenQueries : fn_glGenQueries)
#define glBeginQuery (g_gl_calls[GLI_glBeginQuery]++, gl_rec_on ? rec_glBeginQuery : fn_glBeginQuery)
#define glEndQuery (g_gl_calls[GLI_glEndQuery]++, gl_rec_on ? rec_glEndQuery : fn_glEndQuery)
#define glQueryCounter (g_gl_calls[GLI_glQueryCounter]++, gl_rec_on ? rec_glQueryCounter : fn_glQueryCounter)
#define glGetQueryObjectiv (g_gl_calls[GLI_glGetQueryObjectiv]++, gl_rec_on ? rec_glGetQueryObjectiv : fn_glGetQueryObjectiv)
#define glGetQueryObjectui64v (g_gl_calls[GLI_glGetQueryObjectui64v]++, gl_rec_on ? rec_glGetQueryObjectui64v : fn_glGetQueryObjectui64v)
#define glVertexAttribIPointer (g_gl_calls[GLI_glVertexAttribIPointer]++, gl_rec_on ? rec_glVertexAttribIPointer : fn_glVertexAttribIPointer)
#define glVertexAttribI1ui (g_gl_calls[GLI_glVertexAttribI1ui]++, gl_rec_on ? rec_glVertexAttribI1ui : fn_glVertexAttribI1ui)
#define glGenFramebuffers (g_gl_calls[GLI_glGenFramebuffers]++, gl_rec_on ? rec_glGenFramebuffers : fn_glGenFramebuffers)
#define glDeleteFramebuffers (g_gl_calls[GLI_glDeleteFramebuffers]++, gl_rec_on ? rec_glDeleteFramebuffers : fn_glDeleteFramebuffers)
#define glBindFramebuffer (g_gl_calls[GLI_glBindFramebuffer]++, gl_rec_on ? rec_glBindFramebuffer : fn_glBindFramebuffer)
#define glFramebufferTexture2D (g_gl_calls[GLI_glFramebufferTexture2D]++, gl_rec_on ? rec_glFramebufferTexture2D : fn_glFramebufferTexture2D)
#define glGenRenderbuffers (g_gl_calls[GLI_glGenRenderbuffers]++, gl_rec_on ? rec_glGenRenderbuffers : fn_glGenRenderbuffers)
#define glBindRenderbuffer (g_gl_calls[GLI_glBindRenderbuffer]++, gl_rec_on ? rec_glBindRenderbuffer : fn_glBindRenderbuffer)
#define glRenderbufferStorage (g_gl_calls[GLI_glRenderbufferStorage]++, gl_rec_on ? rec_glRenderbufferStorage : fn_glRenderbufferStorage)
#define glFramebufferRenderbuffer (g_gl_calls[GLI_glFramebufferRenderbuffer]++, gl_rec_on ? rec_glFramebufferRenderbuffer : fn_glFramebufferRenderbuffer)
#define glCheckFramebufferStatus (g_gl_calls[GLI_glCheckFramebufferStatus]++, gl_rec_on ? rec_glCheckFramebufferStatus : fn_glCheckFramebufferStatus)
#define glBlitFramebuffer (g_gl_calls[GLI_glBlitFramebuffer]++, gl_rec_on ? rec_glBlitFramebuffer : fn_glBlitFramebuffer)
#define glFenceSync (g_gl_calls[GLI_glFenceSync]++, gl_rec_on ? rec_glFenceSync : fn_glFenceSync)
#define glClientWaitSync (g_gl_calls[GLI_glClientWaitSync]++, gl_rec_on ? rec_glClientWaitSync : fn_glClientWaitSync)
#define glDeleteSync (g_gl_calls[GLI_glDeleteSync]++, gl_rec_on ? rec_glDeleteSync : fn_glDeleteSync)
#define glDeleteProgram (g_gl_calls[GLI_glDeleteProgram]++, gl_rec_on ? rec_glDeleteProgram : fn_glDeleteProgram)
#define glDeleteShader (g_gl_calls[GLI_glDeleteShader]++, gl_rec_on ? rec_glDeleteShader : fn_glDeleteShader)
#define glDetachShader (g_gl_calls[GLI_glDetachShader]++, gl_rec_on ? rec_glDetachShader : fn_glDetachShader)
#define glDeleteBuffers (g_gl_calls[GLI_glDeleteBuffers]++, gl_rec_on ? rec_glDeleteBuffers : fn_glDeleteBuffers)
#define glGetProgramBinary (g_gl_calls[GLI_glGetProgramBinary]++, gl_rec_on ? rec_glGetProgramBinary : fn_glGetProgramBinary)
#define glProgramBinary (g_gl_calls[GLI_glProgramBinary]++, gl_rec_on ? rec_glProgramBinary : fn_glProgramBinary)
#define glProgramParameteri (g_gl_calls[GLI_glProgramParameteri]++, gl_rec_on ? rec_glProgramParameteri : fn_glProgramParameteri)
#define glMaxShaderCompilerThreadsKHR (g_gl_calls[GLI_glMaxShaderCompilerThreadsKHR]++, gl_rec_on ? rec_glMaxShaderCompilerThreadsKHR : fn_glMaxShaderCompilerThreadsKHR)
#define glMaxShaderCompilerThreadsARB (g_gl_calls[GLI_glMaxShaderCompilerThreadsARB]++, gl_rec_on ? rec_glMaxShaderCompilerThreadsARB : fn_glMaxShaderCompilerThreadsARB)
#define glBufferStorage (g_gl_calls[GLI_glBufferStorage]++, gl_rec_on ? rec_glBufferStorage : fn_glBufferStorage)
#define glBindTextures (g_gl_calls[GLI_glBindTextures]++, gl_rec_on ? rec_glBindTextures : fn_glBindTextures)
#define glLogicOp (g_gl_calls[GLI_glLogicOp]++, gl_rec_on ? rec_glLogicOp : fn_glLogicOp)
#define glVertexAttribDivisor (g_gl_calls[GLI_glVertexAttribDivisor]++, gl_rec_on ? rec_glVertexAttribDivisor : fn_glVertexAttribDivisor)
#define glMultiDrawElementsIndirect (g_gl_calls[GLI_glMultiDrawElementsIndirect]++, gl_rec_on ? rec_glMultiDrawElementsIndirect : fn_glMultiDrawElementsIndirect)
