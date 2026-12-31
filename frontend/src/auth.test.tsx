import React from 'react';
import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {App} from './main';
import {api, setSession} from './api';

afterEach(()=>{setSession(null);cleanup();vi.restoreAllMocks();history.replaceState(null,'','/login')});
describe('authentication',()=>{
 it('shows login and navigates to registration',()=>{
  history.replaceState(null,'','/login');render(<App/>);
  expect(screen.getByRole('heading',{name:'Welcome back'})).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Create an account'}));
  expect(screen.getByRole('heading',{name:'Create your account'})).toBeTruthy();
 });
 it('prevents registration with mismatched passwords',()=>{
  history.replaceState(null,'','/register');const post=vi.spyOn(api,'post');render(<App/>);
  fireEvent.change(screen.getByLabelText('Full name'),{target:{value:'Test User'}});
  fireEvent.change(screen.getByLabelText('Email address'),{target:{value:'test@example.com'}});
  fireEvent.change(screen.getByLabelText('Password'),{target:{value:'password-one'}});
  fireEvent.change(screen.getByLabelText('Confirm password'),{target:{value:'password-two'}});
  fireEvent.click(screen.getByRole('button',{name:/Create account/}));
  expect(screen.getByRole('alert').textContent).toContain('Passwords do not match');
  expect(post).not.toHaveBeenCalled();
 });
 it('redirects a staff member to the live notification matrix',async()=>{
  history.replaceState(null,'','/login');
  vi.spyOn(api,'post').mockResolvedValue({data:{access:'access',refresh:'refresh',user:{id:1,name:'Admin',email:'admin@example.com',is_staff:true}}});
  vi.spyOn(api,'get').mockImplementation(async (path)=>{
   if(path==='/triggers/') return {data:{results:[{id:1,name:'Login',slug:'login',description:'',enabled:true}],next:null}};
   if(path==='/templates/') return {data:{results:[],next:null}};
   throw new Error('Push unavailable');
  });
  render(<App/>);
  fireEvent.change(screen.getByLabelText('Email address'),{target:{value:'admin@example.com'}});
  fireEvent.change(screen.getByLabelText('Password'),{target:{value:'password'}});
  fireEvent.click(screen.getByRole('button',{name:/Sign in/}));
  expect(await screen.findByRole('heading',{name:'Notification settings'})).toBeTruthy();
  expect(await screen.findByText('Login')).toBeTruthy();
  expect(screen.getAllByRole('button',{name:/Create template/})).toHaveLength(3);
 });
});
